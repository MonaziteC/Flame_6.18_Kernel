#!/usr/bin/env python3
"""R12 offline RAM kit gate. Never calls adb, fastboot or writes a real disk.

Reuse ONLY the exact delivered R11 DTB and R10-derived ramdisk. Recheck all
ramdisk module version imports against the newly linked Image. No pyelftools
dependency. The QEMU evidence log must identify these exact bytes and contain
all mandatory fixture markers, but remains offline evidence, not phone PASS.
"""
import argparse
import gzip
import hashlib
import json
import pathlib as p
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import zlib
import zipfile

R11_ZIP = 'acf71251a2c150dcf51c4c5ee77c52fb1a930618217764dfd0eb9c81a2d8b047'
R11_LOADER = '0d59ef26bbf70e63d68a53dd1d30cab0590c1a7315c6183d2a0a216bb731badc'
R11_CONFIG = '8d30b5d3b40dae7de75dc286f15a1e8f16de7b27d630b36f747c4905814790a2'
R11_BOOT = '8cd18970ee766d72c920898001a8101786cd3b9aff7bee37ad862c17a4fd7e72'
R11_IMAGE = 'e613051b7480b0e945aeea3ca01f73a71e549804f026740174a693e3d59a0b51'
R11_DTB = '51ea6a2d44efe1303dd7efb37ee06f612aaf129103ebf5c820cf980374d169a2'
R10_RD = 'a443971b11c758ff10c6abff660d82165e8fbc74f3a3a223744b3f1e8cdaa0b1'
MARKERS = (
    'FLAME-PROBE PID1_READY', 'search=explicit exit=0',
    'V18 using PixelOS system-as-root', 'V18 PID1 exec /system/bin/init selinux_setup',
    'V18 CI PID1 HANDOFF OK', 'V18 reboot observer registered',
    'V18 restart request pid=1', 'fixture reboot test',
    'V18 CI CGROUP MIGRATION OK', 'V18 t=',
    'V18 CI DM NAMES OK', 'V18 CI FIRMWARE FSTAB OK')
def need(ok, reason):
    if not ok:
        raise ValueError(reason)

def sha(data): return hashlib.sha256(data).hexdigest()
def file_sha(path): return sha(path.read_bytes())
def pad(x): return x+bytes(-len(x)%4096)
def boot_id(*parts):
    h=hashlib.sha1()
    for x in parts:
        h.update(x)
        h.update(struct.pack('<I',len(x)))
    return h.digest().ljust(32,b'\0')

def split_boot(data):
    need(len(data)>=4096 and data[:8]==b'ANDROID!', 'not Android boot image')
    need(struct.unpack_from('<II',data,36)==(4096,2),'not boot v2 / 4K')
    need(struct.unpack_from('<I',data,24)==(0,),'unexpected second stage')
    need(struct.unpack_from('<IQ',data,1632)==(0,0),'unexpected recovery DTBO')
    need(struct.unpack_from('<I',data,1644)==(1660,), 'unexpected boot header size')
    k,r=struct.unpack_from('<I4xI',data,8)
    d=struct.unpack_from('<I',data,1648)[0]
    cursor=4096
    parts=[]
    for size in (k,r,d):
        need(size>0 and cursor+size<=len(data),'invalid section size')
        x=data[cursor:cursor+size];parts.append(x)
        cursor+=len(pad(x))
    need(data[4096:]==b''.join(map(pad,parts)), 'unexpected padding/trailer')
    need(data[576:608]==boot_id(parts[0],parts[1],b'',b'',parts[2]),'boot id mismatch')
    need(parts[2][:4]==b'\xd0\x0d\xfe\xed','invalid flattened tree')
    cmd=(data[64:576]+data[608:1632]).rstrip(b'\0').replace(b'\0',b' ')
    need(not re.search(rb'(?:^|\s)(?:enforcing=0|selinux=0|androidboot\.selinux=permissive)(?:\s|$)',cmd),'unsafe SELinux boot flag')
    return bytearray(data[:4096]),*parts

def kit_read(kit,name):
    if kit.is_dir():
        return (kit/name).read_bytes()
    with zipfile.ZipFile(kit) as z:
        member='kit/'+name
        need(z.namelist().count(member)==1,'missing or duplicate R11 ZIP member '+member)
        return z.read(member)

def manifest(kit):
    files={'1-loader.img','2-ram.img'}
    out={}
    for line in kit_read(kit,'SHA256SUMS').decode('ascii').splitlines():
        m=re.fullmatch(r'([a-f0-9]{64})  ([12]-(?:loader|ram)\.img)',line)
        need(m is not None,'malformed SHA256SUMS')
        digest,name=m.groups()
        need(name in files and name not in out,'unexpected file or duplicate hash')
        need(sha(kit_read(kit,name))==digest,f'{name}: hash mismatch')
        out[name]=digest
    need(set(out)==files,'missing manifest entry')
    return out

def baseline(kit):
    if kit.is_file():
        need(file_sha(kit)==R11_ZIP,'not exact published R11 ZIP')
    sums=manifest(kit)
    need(sums['1-loader.img']==R11_LOADER,'not exact R11 loader')
    need(sums['2-ram.img']==R11_BOOT,'not exact published R11 2-ram.img')
    h,k,rd,dtb=split_boot(kit_read(kit,'2-ram.img'))
    need(sha(gzip.decompress(k))==R11_IMAGE,'R11 Image digest mismatch')
    need(sha(rd)==R10_RD,'R10 ramdisk digest mismatch')
    need(sha(dtb)==R11_DTB,'R11 DTB digest mismatch')
    return h,k,rd,dtb,sums

def cpio(data):
    r=gzip.decompress(data)
    at=0
    seen=set()
    while at+110<=len(r):
        need(r[at:at+6]==b'070701','unsupported ramdisk cpio')
        sizes=[int(r[at+6+i*8:at+14+i*8],16) for i in range(13)]
        n,k=sizes[11],sizes[6]
        at+=110
        need(n>0 and at+n<=len(r) and r[at+n-1]==0,'invalid cpio name')
        name=r[at:at+n-1].decode()
        at=(at+n+3)&~3
        if name=='TRAILER!!!':
            return
        need(name not in seen and at+k<=len(r),'duplicate or truncated cpio entry')
        seen.add(name)
        yield name,r[at:at+k]
        at=(at+k+3)&~3
    raise ValueError('cpio trailer missing')

def elf_sections(raw):
    need(raw[:7]==b'\x7fELF\x02\x01\x01','not ELF64 little endian')
    need(len(raw)>64 and struct.unpack_from('<H',raw,18)[0]==183,'not ARM64 module')
    shoff=struct.unpack_from('<Q',raw,40)[0]
    ent,num,strings=struct.unpack_from('<HHH',raw,58)
    need(ent==64 and 0<num<65535 and 0<strings<num and shoff+ent*num<=len(raw),'invalid ELF section table')
    def entry(i):return struct.unpack_from('<IIQQQQIIQQ',raw,shoff+i*ent)
    def payload(sh):
        off,size=sh[4:6];need(off+size<=len(raw),'truncated ELF section')
        return raw[off:off+size]
    names=payload(entry(strings))
    sections={}
    for idx in range(1,num):
        sh=entry(idx); start=sh[0]
        need(start<len(names) and b'\0' in names[start:],'invalid ELF section name')
        name=names[start:names.index(b'\0',start)].decode()
        if name in ('.modinfo','__versions'):
            need(name not in sections,'duplicate relevant ELF section')
            sections[name]=payload(sh)
    need(set(sections)=={'.modinfo','__versions'},'module imports missing')
    return sections

def abi(out,rd):
    release=(out/'include/config/kernel.release').read_text().strip()
    vs={}
    for ln in (out/'vmlinux.symvers').read_text().splitlines():
        if not ln.strip():continue
        cols=ln.split();symbol=cols[1];crc=int(cols[0],0)
        need(symbol not in vs or vs[symbol]==crc,'ambiguous kernel symbol CRC')
        vs[symbol]=crc
    count=0;nm=0
    for name,raw in cpio(rd):
        if not name.endswith('.ko'):continue
        s=elf_sections(raw)
        magic=[x for x in s['.modinfo'].split(b'\0') if x.startswith(b'vermagic=')]
        need(len(magic)==1 and magic[0].split(b' ')[0]==b'vermagic='+release.encode(), name+': vermagic mismatch')
        data=s['__versions']
        need(len(data)>0 and len(data)%64==0,name+': invalid version table')
        for off in range(0,len(data),64):
            crc,bname=struct.unpack_from('<Q56s',data,off)
            symbol=bname.split(b'\0')[0].decode()
            need(vs.get(symbol)==crc, name+': CRC mismatch '+symbol)
            count+=1
        nm+=1
    need(nm==8 and count==420,f'expected 8 modules / 420 refs, got {nm}/{count}')
    return {'modules':nm,'references':count,'release':release}

def check_img(out,raw,old):
    need(raw[56:60]==b'ARM\x64','not native ARM64 Image')
    begin=raw.index(b'IKCFG_ST')+8
    cfg=zlib.decompress(raw[begin:],31)
    need(cfg==(out/'.config').read_bytes(),'embedded .config mismatch')
    old_cfg=zlib.decompress(old[old.index(b'IKCFG_ST')+8:],31)
    need(sha(old_cfg)==R11_CONFIG,'unexpected R11 embedded config')
    need(cfg in (old_cfg,old_cfg.replace(b'# CONFIG_DRM_MSM_VALIDATE_XML is not set\n',b'',1)),'R11 active kernel config changed')
    for option in ('CONFIG_SECURITY_SELINUX=y','CONFIG_ARM64_4K_PAGES=y',
                   'CONFIG_MODVERSIONS=y','CONFIG_SND_SOC_QDSP6_FLAME_RESEARCH=y',
                   'CONFIG_DRM_MSM=y','CONFIG_MFD_CS40L2X=y',
                   '# CONFIG_VIDEO_QCOM_VENUS is not set'):
        need(option.encode() in cfg.splitlines(),f'config lost: {option}')
    need(sha(raw)!=R11_IMAGE,'Image unchanged from R11; R12 not rebuilt')
    need(b'Flame AVCS R12' in raw,'R12 media protocol marker absent')
    need(b'Flame AVCS R12 Result\0' in raw and b'Flame AVCS R12 Command\0' in raw,'R12 controls absent')
    need(b'Flame Media Command\0' not in raw,'legacy R11 command control still exposed')

def qemu_evidence(log,image_digest,rd_digest):
    s=log.read_text(errors='replace')
    need(image_digest in s and rd_digest in s,'QEMU evidence not bound to Image and ramdisk')
    for m in MARKERS:need(m in s,'QEMU smoke marker missing: '+m)
    need('V18 early capture closed' in s or 'V18 CDC retained' in s,'QEMU console state missing')
    need('V18 configfs cleanup incomplete' not in s,'QEMU configfs gate failed')

def unchanged_source(root,manifest_file):
    # Output digest manifest must cover every integrated source in R11 manifest,
    # supplemented by all files in the reviewed R12 delta.
    rows=manifest_file.read_text('ascii').splitlines()
    need(len(rows)>=62,'R12 source manifest incomplete')
    seen=set()
    for row in rows:
        m=re.fullmatch(r'([a-f0-9]{64})  ([A-Za-z0-9_.+/-]+)',row);need(m is not None,'bad R12 source manifest')
        digest,name=m.groups();path=p.PurePosixPath(name)
        need(not path.is_absolute() and '..' not in path.parts and name not in seen,'unsafe duplicate source path')
        need(file_sha(root/name)==digest,'source digest mismatch '+name);seen.add(name)
    return len(seen)

def pack(args):
    h,old_kernel,rd,dtb,sums=baseline(args.r11_kit)
    raw=(args.out/'arch/arm64/boot/Image').read_bytes()
    check_img(args.out,raw,gzip.decompress(old_kernel))
    abi_result=abi(args.out,rd)
    qemu_evidence(args.qemu_log,sha(raw),sha(rd))
    sources=unchanged_source(args.src,args.source_manifest)
    need(not args.kit.exists(),'output kit exists; refusing overwrite')
    args.kit.mkdir(parents=True)
    (args.kit/'1-loader.img').write_bytes(kit_read(args.r11_kit,'1-loader.img'))
    ker=gzip.compress(raw,compresslevel=6,mtime=0)
    struct.pack_into('<I',h,8,len(ker))
    h[576:608]=boot_id(ker,rd,b'',b'',dtb)
    result=bytes(h)+pad(ker)+pad(rd)+pad(dtb)
    _,k2,r2,d2=split_boot(result)
    need(gzip.decompress(k2)==raw and r2==rd and d2==dtb,'repack body differs')
    (args.kit/'2-ram.img').write_bytes(result)
    (args.kit/'Probe.ps1').write_bytes(kit_read(args.r11_kit,'Probe.ps1'))
    (args.kit/'README.md').write_text('# Flame V29 R12 internal muted audio validation\n\n'
        'Only non-XL Pixel 4, existing compatible vendor, slot b. '
        'Use the supplied Windows 01-Boot.cmd and 02-Test.cmd.\n'
        'The two fastboot boot commands load RAM only. No flash, no slot switch. '
        'Keep boot-v29-*.log. This candidate does not claim speaker output.\n',encoding='utf-8')
    hashes={n:file_sha(args.kit/n) for n in ('1-loader.img','2-ram.img')}
    need(hashes['1-loader.img']==sums['1-loader.img'],'loader changed')
    (args.kit/'SHA256SUMS').write_text(''.join(f'{digest}  {name}\n' for name,digest in hashes.items()),encoding='ascii')
    manifest(args.kit)
    evidence={'source_files':sources,'Image':sha(raw),'ramdisk':sha(rd),'DTB':sha(dtb),
              **hashes,**abi_result,'QEMU':'fixture markers verified; no hardware claim'}
    print(json.dumps(evidence,indent=2))

def selftest():
    # Exercise the byte-level parser and reject bad digest, trailing data, and
    # unsafe boot arguments without manipulating any real image.
    dtb=b'\xd0\x0d\xfe\xed'+b'x'*64
    rd=gzip.compress(b'ramdisk',mtime=0);k=gzip.compress(b'kernel',mtime=0)
    h=bytearray(4096);h[:8]=b'ANDROID!'
    struct.pack_into('<I4xI',h,8,len(k),len(rd));struct.pack_into('<II',h,36,4096,2)
    struct.pack_into('<II',h,1644,1660,len(dtb));h[576:608]=boot_id(k,rd,b'',b'',dtb)
    valid=bytes(h)+pad(k)+pad(rd)+pad(dtb)
    need(split_boot(valid)[1:]==(k,rd,dtb),'synthetic valid rejected')
    for bad in (valid+b'!',valid[:576]+bytes(32)+valid[608:],
                valid[:64]+b'enforcing=0 '+valid[76:],
                valid[:1644]+struct.pack('<I',1659)+valid[1648:]):
        try:split_boot(bad)
        except ValueError:continue
        raise AssertionError('malformed image was accepted')
    print('synthetic boot parser: 1 valid + 4 rejection cases passed')

def main():
    a=argparse.ArgumentParser(description=__doc__)
    sub=a.add_subparsers(dest='cmd',required=True)
    s=sub.add_parser('baseline');s.add_argument('r11_kit',type=p.Path)
    s=sub.add_parser('extract');s.add_argument('r11_kit',type=p.Path);s.add_argument('dest',type=p.Path)
    s=sub.add_parser('pack')
    for name in ('r11-kit','src','out','qemu-log','source-manifest','kit'):
        s.add_argument('--'+name,required=True,type=p.Path)
    sub.add_parser('self-test')
    args=a.parse_args()
    if args.cmd=='self-test':selftest()
    elif args.cmd=='pack':pack(args)
    else:
        _,_,rd,dtb,sums=baseline(args.r11_kit)
        print(json.dumps({**sums,'ramdisk':sha(rd),'DTB':sha(dtb)},indent=2))
        if args.cmd=='extract':
            args.dest.mkdir(parents=True,exist_ok=False)
            (args.dest/'ramdisk.gz').write_bytes(rd);(args.dest/'sm8150-google-flame.dtb').write_bytes(dtb)
if __name__=='__main__':
    main()
