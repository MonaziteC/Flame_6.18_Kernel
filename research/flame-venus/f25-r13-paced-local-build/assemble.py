#!/usr/bin/env python3
"""Create the source-only local-proof tree on a new path, never on a phone."""
import argparse, hashlib, json, os, shutil, subprocess, tempfile
from pathlib import Path

def sha(x): return hashlib.sha256(x.read_bytes()).hexdigest()
def checked(x, expect):
    if not x.is_file() or sha(x) != expect: raise ValueError('mismatched source: '+str(x))
def tree_id(path):
    # Hash the exact upstream tree including executable flags/symlinks, excluding only .git at its root.
    def obj(kind,data): return hashlib.sha1(kind + b' ' + str(len(data)).encode()+b'\0'+data).digest()
    def tree(d):
        vals=[]
        for f in d.iterdir():
            if f.name=='.git' and d==path: continue
            n=os.fsencode(f.name)
            if f.is_symlink(): mode,key,v=b'120000',n,obj(b'blob',os.fsencode(os.readlink(f)))
            elif f.is_dir(): mode,key,v=b'40000',n+b'/',tree(f)
            elif f.is_file(): mode,key,v=(b'100755' if f.stat().st_mode & 0o111 else b'100644'),n,obj(b'blob',f.read_bytes())
            else: raise ValueError('nonregular source:'+str(f))
            vals.append((key,mode+b' '+n+b'\0'+v))
        return obj(b'tree',b''.join(v for _,v in sorted(vals)))
    return tree(path).hex()

def prepare(venus, upstream, out):
    lock=json.loads(Path(__file__).with_name('source-lock.json').read_text())
    out=out.resolve(); venus=venus.resolve(); upstream=upstream.resolve()
    if out.exists(): raise ValueError('output path exists')
    if tree_id(upstream)!=lock['upstream_tree']: raise ValueError('wrong immutable upstream v4l2_codec2')
    for p,h in lock['repository_inputs'].items(): checked(venus/p,h)
    out.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
        construct=Path(tmp)/'candidate';construct.mkdir()
        upstream_copy=construct/'upstream'
        shutil.copytree(upstream,upstream_copy,ignore=shutil.ignore_patterns('.git'),symlinks=True)
        r12=venus/'f25-r12-c2-first-au'
        joint=construct/'joint';joint.mkdir()
        # A reproducible source-only tree: never bring local outputs or stale .o from a dirty checkout.
        for path in lock['repository_inputs']:
            if not path.startswith('f25-r12-c2-first-au/'): continue
            rel=Path(path).relative_to('f25-r12-c2-first-au');f=joint/rel;f.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(r12/rel,f)
        for where,patch in ((upstream_copy,'f25-codec2-mmap/0001-flame-venus-c2-mmap.patch'),(upstream_copy,'f25-r11-c2-preflight/0001-c2-preflight-r11.patch'),(joint,'f25-paced-avc/0001-paced-split.patch')):
            with (venus/patch).open('rb') as inp: subprocess.run(['patch','-p1','--fuzz=0','--batch','--forward'],cwd=where,stdin=inp,stdout=subprocess.DEVNULL,check=True)
        for filename,h in lock['local_gate_preimages'].items():
            f=upstream_copy/filename; checked(f,h);raw=f.read_bytes()
            import re
            new,cnt=re.subn(rb'\bkVerified\b',b'localProofGate()',raw)
            if cnt!=(2 if f.name=='V4L2Device.cpp' else 1): raise ValueError(filename)
            outp=construct/'local-src'/filename;outp.parent.mkdir(parents=True,exist_ok=True);outp.write_bytes(new)
        for path,h in lock['critical_output_sources'].items(): checked(construct/path,h)
        construct.rename(out)

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('venus',type=Path);p.add_argument('upstream',type=Path);p.add_argument('new_output',type=Path)
    a=p.parse_args();prepare(a.venus,a.upstream,a.new_output)
    print('Exact local C2 candidate sources created. No device action, Android service registration, or new kernel-release approval.')
