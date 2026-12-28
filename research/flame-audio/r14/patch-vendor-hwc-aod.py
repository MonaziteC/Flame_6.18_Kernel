#!/usr/bin/env python3
"""Prepare a NEW engineering vendor image replacing only the known Flame HWC.

Never modify the source image, sign/un-sign AVB, flash, mount, or change policy.
Requires an already authorized, raw EXT4 engineering image without AVB footer.
"""
from pathlib import Path
import argparse, hashlib, os, re, struct, subprocess, tempfile, sys

TARGET='/bin/hw/android.hardware.composer.hwc3-service.drm'
OLD='fa84075c507c1561169395862a8857d2324236012e5330fab4397384ee7720cb'
NEW='4bbc4ba9a88e3cca10ecead9322f82e42bd0707b615c60780c997df2383813cf'
LABEL=b'u:object_r:hal_graphics_composer_default_exec:s0\x00'
DEBUGFS=os.environ.get('DEBUGFS','debugfs')
E2FSCK=os.environ.get('E2FSCK','e2fsck')

def sha(p):
    h=hashlib.sha256()
    with p.open('rb') as f:
        for block in iter(lambda:f.read(1024*1024),b''):h.update(block)
    return h.hexdigest()

def debugfs(image, command, rw=False):
    args=[DEBUGFS]+(['-w'] if rw else [])+['-R',command,str(image)]
    p=subprocess.run(args,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True)
    if p.returncode or re.search(r'File not found|File exists|Could not allocate|Usage:|not supported|while trying to',p.stdout,re.I):
        raise RuntimeError(f"debugfs {command}:\n{p.stdout}")
    return p.stdout

def exact_metadata(image, scratch, name, expected_sha):
    statout=debugfs(image,'stat '+TARGET)
    if not re.search(r'Type:\s*regular\b',statout) or not re.search(r'Mode:\s*0755\b',statout):
        raise RuntimeError('Unexpected HWC file type/mode: '+statout)
    if not re.search(r'User:\s*0\b\s+Group:\s*2000\b',statout) or not re.search(r'Links:\s*1\b',statout):
        raise RuntimeError('Unexpected HWC file UID/GID/link count: '+statout)
    x=debugfs(image,'ea_list '+TARGET)
    entries=re.findall(r'^\s+([A-Za-z0-9_.-]+) \(',x,re.M)
    if entries != ['security.selinux']:
        raise RuntimeError('Unexpected extended attributes; do not discard: '+x)
    lab=scratch/(name+'.context')
    debugfs(image,f'ea_get -f {lab} {TARGET} security.selinux')
    if lab.read_bytes()!=LABEL:
        raise RuntimeError('Unexpected SELinux context; stop.')
    path=scratch/(name+'.elf')
    debugfs(image,f'dump {TARGET} {path}')
    actual=sha(path)
    if actual!=expected_sha:
        raise RuntimeError(f'HWC SHA mismatch: expected {expected_sha}, actual {actual}')
    return actual

def raw_unsigned(image):
    with image.open('rb') as f:
        if image.stat().st_size<4096:
            raise RuntimeError('Image too small.')
        f.seek(1024+56)
        if f.read(2)!=b'\x53\xef':
            raise RuntimeError('Not a raw ext4 image; no conversion/AVB mutation.')
        f.seek(-64,os.SEEK_END)
        if f.read(4)==b'AVBf':
            raise RuntimeError('AVB footer exists. Use normal authorized signed rebuild, not this delta.')

def check_fs(image, repair=False):
    p=subprocess.run([E2FSCK,'-fy' if repair else '-fn',str(image)])
    if p.returncode not in ((0,1) if repair else (0,)):
        raise RuntimeError(f'e2fsck returned {p.returncode}')

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--input',required=True,type=Path)
    ap.add_argument('--output',required=True,type=Path)
    ap.add_argument('--binary',required=True,type=Path)
    a=ap.parse_args()
    src=a.input.resolve(strict=True); dst=a.output.absolute(); binary=a.binary.resolve(strict=True)
    if dst.exists() or dst.is_symlink() or dst.resolve()==src:
        raise RuntimeError('Output must be a new path, never source.')
    if sha(binary)!=NEW:
        raise RuntimeError('Replacement HWC SHA mismatch.')
    raw_unsigned(src)
    source_sha=sha(src)
    check_fs(src)
    created=False
    with tempfile.TemporaryDirectory(prefix='flame-hwc-aod-') as td:
        temp=Path(td)
        exact_metadata(src,temp,'original',OLD)
        # O_EXCL creates an output exclusively owned by this action. cp copies
        # onto this new file, and source is used read-only throughout.
        fd=os.open(dst,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600);os.close(fd);created=True
        try:
            subprocess.run(['cp','--reflink=auto','--sparse=always','--',str(src),str(dst)],check=True)
            raw_unsigned(dst)
            new=temp/'replacement.elf';new.write_bytes(binary.read_bytes());new.chmod(0o755)
            label=temp/'label';label.write_bytes(LABEL)
            debugfs(dst,'rm '+TARGET,True)
            debugfs(dst,f'write {new} {TARGET}',True)
            for field,value in [('uid','0'),('gid','2000'),('mode','0100755')]:
                debugfs(dst,f'set_inode_field {TARGET} {field} {value}',True)
            debugfs(dst,f'ea_set -f {label} {TARGET} security.selinux',True)
            check_fs(dst,True)
            check_fs(dst)
            exact_metadata(dst,temp,'replacement',NEW)
            raw_unsigned(dst)
            if sha(src)!=source_sha:
                raise RuntimeError('Input changed during operation; do not use output.')
            print('PASS original vendor unchanged:',source_sha)
            print('PASS replacement HWC SHA:',NEW)
            print('PASS UID=0 GID=2000 mode=0100755 original SELinux label and no extra xattrs')
            print('PASS output raw ext4, fsck clean, no AVB footer added/removed:',dst)
            print('PASS output image SHA:',sha(dst))
        except Exception:
            if created: dst.unlink(missing_ok=True)
            raise

if __name__=='__main__':
    try: main()
    except Exception as e:
        print('STOP:',e,file=sys.stderr);sys.exit(1)
