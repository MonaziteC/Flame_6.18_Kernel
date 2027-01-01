#!/usr/bin/env python3
"""Offline R15 RAM repack from separately reviewed local R13 template + actual linked R15 Kbuild outputs.
No partition or device I/O; source-only. All artifact pins come from an independently reviewed private manifest.
"""
import argparse, hashlib, importlib.util, json, re, struct, sys, zipfile
from pathlib import Path
from types import SimpleNamespace as NS
HEX=re.compile(r'^[a-f0-9]{64}$')
def H(b):return hashlib.sha256(b).hexdigest()
def sh(p):
    need(p.is_file() and not p.is_symlink(),'regular input: '+p.name)
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def need(x,m):
    if not x:raise ValueError(m)
def locked(p,w):need(HEX.fullmatch(w) and sh(p)==w,'artifact hash: '+p.name)
def notes(p):
    """Read actual little-endian ELF64 note section; no artifact written."""
    with p.open('rb') as f:
        hd=f.read(64);need(hd[:6]==b'\x7fELF\x02\x01' and struct.unpack_from('<H',hd,18)[0]==183,'AArch64 ELF64 required')
        off=struct.unpack_from('<Q',hd,40)[0];esz,num,si=struct.unpack_from('<HHH',hd,58)
        need(esz==64 and 0<si<num<=65535,'section table geometry');f.seek(off);rows=f.read(esz*num);need(len(rows)==esz*num,'section table short')
        def row(i):return struct.unpack_from('<IIQQQQIIQQ',rows,i*esz)
        ss=row(si);need(ss[5]<64*1024*1024,'string table bounds');f.seek(ss[4]);strings=f.read(ss[5]);need(len(strings)==ss[5],'string table short')
        found=[]
        for i in range(num):
            x=row(i);end=strings.find(b'\0',x[0]);need(end>=0,'section name bounds')
            if strings[x[0]:end]==b'.notes':need(x[5]<=65536,'note bounds');f.seek(x[4]);found.append(f.read(x[5]))
        need(len(found)==1 and found[0],'actual kernel notes missing');return found[0]
def main():
    p=argparse.ArgumentParser(description=__doc__)
    for n in ('r13-zip','stock-parser','kbuild-out','early-dir','late-dir','dtb','abi-receipt','btf-receipt','reviewed-lock'):
        p.add_argument('--'+n,type=Path,required=True)
    p.add_argument('--reviewed-lock-sha256',required=True);p.add_argument('--output',type=Path,help='fresh private directory; omit for verify-only')
    a=p.parse_args();locked(a.reviewed_lock,a.reviewed_lock_sha256);L=json.loads(a.reviewed_lock.read_bytes())
    fields={'schema','release','stock_parser_sha256','r13_zip_sha256','base_ram_sha256','loader_sha256','kernel_gz_sha256','vmlinux_sha256','vmlinux_symvers_sha256','module_symvers_sha256','config_sha256','kernel_notes_sha256','dtb_sha256','abi_sha256','btf_sha256','ram_sha256','ram_bytes'}
    need(set(L)==fields and L['schema']=='r15-ram-repack-private-v1' and L['release']=='6.18.39-4k-g3dd93d5f1d92-dirty-f25-r15-joint','private manifest schema')
    need(all(HEX.fullmatch(L[k]) for k in fields if k.endswith('sha256')),'invalid artifact pin')
    locked(a.stock_parser,L['stock_parser_sha256']);sp=importlib.util.spec_from_file_location('reviewed_repack_parser',a.stock_parser);r=importlib.util.module_from_spec(sp);sys.modules[sp.name]=r;sp.loader.exec_module(r)
    locked(a.r13_zip,L['r13_zip_sha256'])
    with zipfile.ZipFile(a.r13_zip) as z:
        raw=z.read('Flame-R13/kit/2-ram.img');loader=z.read('Flame-R13/kit/1-loader.img');old=json.loads(z.read('Flame-R13/kit/REPACK-VERIFICATION.json'))
    need(H(raw)==L['base_ram_sha256'] and H(loader)==L['loader_sha256'],'R13 boot pair preimage')
    head,parts,_=r.parse_boot(raw);records=r.walk_cpio(r.unpack_gzip(parts[1]));need(H(parts[0])==old['kernel_sha256'] and H(parts[1])==old['ramdisk_sha256'] and H(parts[4])==old['direct_dtb_sha256'],'R13 split artifact mismatch')
    release=L['release'];out=a.kbuild_out;need((out/'include/config/kernel.release').read_text().strip()==release,'R15 release')
    for n,k in [('arch/arm64/boot/Image.gz','kernel_gz_sha256'),('vmlinux','vmlinux_sha256'),('vmlinux.symvers','vmlinux_symvers_sha256'),('Module.symvers','module_symvers_sha256'),('.config','config_sha256')]:locked(out/n,L[k])
    need(H(notes(out/'vmlinux'))==L['kernel_notes_sha256'],'actual kernel notes hash')
    img=(out/'arch/arm64/boot/Image.gz').read_bytes();unpacked=r.unpack_gzip(img)
    need(unpacked==(out/'arch/arm64/boot/Image').read_bytes() and unpacked[56:60]==b'ARMd' and b'Linux version '+release.encode()+b' ' in unpacked,'R15 raw image/gzip mismatch')
    locked(a.dtb,L['dtb_sha256']);dtb=a.dtb.read_bytes();locked(a.abi_receipt,L['abi_sha256']);locked(a.btf_receipt,L['btf_sha256'])
    abi=json.loads(a.abi_receipt.read_bytes());btf=json.loads(a.btf_receipt.read_bytes());rows=abi['actual_modules']
    need(abi['release']==release and abi['modules']==len(rows)==len(btf)==108 and set(rows)==set(btf) and sum(x['crc_count'] for x in rows.values())==5849,'R15 full module/CRC set')
    need(all(v['new_types']>0 and v['relocated_actual_base']==(rows[n]['k']!='in-tree') for n,v in btf.items()) and sum(v['relocated_actual_base'] for v in btf.values())==9,'99+9 exact-base BTF set')
    modules={};seen={}
    for kind,d in [('early',a.early_dir),('manual-gate',a.late_dir),('in-tree',out)]:
        for f in d.rglob('*.ko'):
            n=f.name;need(n not in seen and n in rows and rows[n]['k']==kind and sh(f)==rows[n]['sha256'],'actual module hash '+n);seen[n]=kind
            if kind=='early':modules[n]=f.read_bytes()
    need(set(seen)==set(rows) and set(modules)==r.EARLY,'complete 108 modules including exactly 8 early')
    for n,data in modules.items():
        meta,crc=r.elf_module(data);need(meta[b'vermagic']==release+' '+r.MAGIC_TAIL and len(crc)==rows[n]['crc_count'],'new early identity '+n)
    rd=r.rebuild_ram(NS(records=records),NS(modules=modules));ram=r.compose(head,[img,rd,parts[2],parts[3],dtb]);hh,pp,_=r.parse_boot(ram);rr=r.walk_cpio(r.unpack_gzip(pp[1]))
    need(pp==[img,rd,parts[2],parts[3],dtb],'exact RAM payload roundtrip');need(all(hh[i]==head[i] for i in range(r.PAGE) if i not in r.MUTABLE),'unrelated header drift')
    diff=[]
    for x,y in zip(records,rr,strict=True):
        need(x.name==y.name and x.prefix==y.prefix,'CPIO metadata prefix mismatch')
        if x.name.startswith('drivers/'):
            n=Path(x.name).name;need(y.body==modules[n] and x.header[:54]+x.header[62:]==y.header[:54]+y.header[62:] and x.body!=y.body,'exact early payload only '+n);diff.append(x.name)
        else:need(x.raw==y.raw,'non-module CPIO entry drift '+x.name)
    need(len(records)==17 and len(diff)==8,'8 replaced and 9 unchanged CPIO entries required')
    need(H(ram)==L['ram_sha256'] and len(ram)==L['ram_bytes'],'repacked RAM differs from independently reviewed expected bytes')
    receipt={'scope':'private offline RAM reproof; hardware not tested','release':release,'ram_sha256':H(ram),'ram_bytes':len(ram),'kernel_notes_sha256':H(notes(out/'vmlinux')),'module_count':108,'crc_imports':5849,'btf_modules':108,'cpio_changed':diff,'cpio_unchanged':len(records)-len(diff),'early_modules':{n:H(b) for n,b in sorted(modules.items())}}
    if a.output:
        need(not a.output.exists() and a.output.parent.is_dir(),'fresh private output directory required');a.output.mkdir(mode=0o700)
        for n,b in [('1-loader.img',loader),('2-ram.img',ram),('REPACK-VERIFICATION.json',(json.dumps(receipt,sort_keys=True,indent=2)+'\n').encode())]:
            f=a.output/n
            with f.open('xb') as o:o.write(b)
            need(sh(f)==H(b),'readback '+n)
    print('PASS: exact repacked RAM, 108 actual modules, 8 changed/9 unchanged CPIO records; hardware not tested.')
if __name__=='__main__':
    try:main()
    except (ValueError, KeyError, OSError,TypeError) as e:raise SystemExit('STOP: '+str(e)) from None
