#!/usr/bin/env python3
"""Repack the verified R11 RAM container only from reviewed complete R13 artifacts."""
import argparse,hashlib,importlib.util,json,sys,tempfile,zipfile
from pathlib import Path
from render_host import req,sha,h,ZIPS,LOADER,OLD_RAM,OLD_DT,KERNEL
from audit_kmi import DEPS,mod,SUFFIX
BASE='Flame-R11/'
SOURCE='381f5a56ba6ab98fcf2c2923a9c28a7dc3809b55ce8e2cda314fcae289bfb211'
DT='1a199c2b36a3fea4af358d6ab7a462d26e3fd1b2e87a8141ff32f607899cff66'
CONFIG='ea81082b5f68415789db98a5077fbefeb8b4f2f89310d09a2f9e8b921c02b1a4'
def load_parser(src):
    req(not src.is_symlink() and sha(src)==SOURCE,'wrong stock repacker implementation')
    spec=importlib.util.spec_from_file_location('r13_reviewed_repack',src);r=importlib.util.module_from_spec(spec);sys.modules[spec.name]=r;spec.loader.exec_module(r);return r
def openbase(zpath,r):
    req(not zpath.is_symlink() and sha(zpath)==ZIPS['Flame-F25-R11-Joint-Codec2-Proof.zip'],'wrong original R11 ZIP')
    with zipfile.ZipFile(zpath) as z:
        loader=z.read(BASE+'kit/1-loader.img');raw=z.read(BASE+'kit/2-ram.img');orig=json.loads(z.read(BASE+'evidence/r11-module-abi.json'))
        proof=json.loads(z.read(BASE+'kit/REPACK-VERIFICATION.json'))
    req(h(loader)==LOADER and h(raw)==OLD_RAM,'wrong parent boot pair')
    hd,p,_=r.parse_boot(raw)
    req(h(p[0])==proof['kernel_sha256'] and h(p[1])==proof['ramdisk_sha256'] and h(p[4])==OLD_DT,'R11 component mismatch')
    rs=r.walk_cpio(r.unpack_gzip(p[1]))
    for x in rs:
        if x.name.startswith('drivers/'):
            name=Path(x.name).name;info,crc,_=mod(x.body);match=[q for q in orig['modules'] if q['module']==name]
            req(name in DEPS and len(match)==1 and all(match[0][k]==info[k] for k in ('magic','name','depends','signature_appended','crc_count','BTF','BTF.base')) and match[0]['sha256']==h(x.body),'bad embedded early module '+name)
    return r.Base(loader,raw,hd,p,rs,b'')
def make_inputs(r,orig,out,early,dt,report,ref):
    req(not report.is_symlink() and sha(report)==ref,'unreviewed ABI report')
    a=r.strict_json(report.read_bytes());image=r.read(out/'arch/arm64/boot/Image',r.MAX_RAW);gz=r.read(out/'arch/arm64/boot/Image.gz')
    req((out/'include/config/kernel.release').read_text().strip()==a['release']==KERNEL and sha(out/'.config')==a['config_sha256']==CONFIG,'wrong ABI/kernel config')
    req(sha(out/'vmlinux')==a['vmlinux_sha256'] and sha(out/'Module.symvers')==a['module_symvers_sha256'],'unpaired linked kernel/exports')
    req(r.unpack_gzip(gz)==image and image[56:60]==b'ARMd' and b'Linux version '+KERNEL.encode()+b' ' in image,'bad Image versus Image.gz')
    req(not dt.is_symlink() and sha(dt)==DT and dt.read_bytes()!=orig.parts[4],'wrong or old DTB')
    syms=r.symvers((out/'Module.symvers').read_bytes());files=list(early.rglob('*.ko'));req(len(files)==8 and {p.name for p in files}==DEPS,'eight early KOs expected')
    rows={row['module']:row for row in a['modules'] if row['kind']=='early'}
    req(a['module_count']==len(a['modules'])==108 and a['all_crc_records']>=5829 and set(rows)==DEPS,'incomplete module ABI review')
    old={Path(e.name).name:r.elf_module(e.body)[0] for e in orig.records if e.name.startswith('drivers/')}
    modules={};counts={}
    for p in files:
        data=r.read(p,32<<20);m,c=r.elf_module(data);o=old[p.name];row=rows[p.name]
        req(row['sha256']==h(data) and row['magic']==m[b'vermagic']==KERNEL+SUFFIX and row['name']==m[b'name']==o[b'name'] and row['depends']==m[b'depends']==o[b'depends'],'wrong early KO '+p.name)
        req(len(c)==row['crc_count'] and all(syms.get(s)==v for s,v in c.items()),'early CRC mismatch: '+p.name)
        counts[p.name]=len(c);modules[p.name]=data
    lock={'schema':1,'purpose':'Flame joint R13 RAM; disabled manual hardware probes','release':KERNEL,'r11_loader_sha256':LOADER,'r11_ram_sha256':OLD_RAM,'config_sha256':CONFIG,'module_symvers_sha256':a['module_symvers_sha256'],'image_sha256':h(image),'image_gz_sha256':h(gz),'vmlinux_sha256':a['vmlinux_sha256'],'direct_dtb_sha256':DT,'early_modules_sha256':{k:h(v) for k,v in sorted(modules.items())},'all_module_abi_receipt_sha256':ref}
    return r.Inputs(gz,image,dt.read_bytes(),modules,lock,{},counts)
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('action',choices=['baseline','inspect','pack'])
    for n in ('stock_repack','r11_zip'):p.add_argument(n,type=Path)
    for n in ('out','early','dtb','module_abi','reviewed_lock','kit'):p.add_argument('--'+n.replace('_','-'),type=Path)
    p.add_argument('--module-abi-sha');a=p.parse_args();r=load_parser(a.stock_repack);b=openbase(a.r11_zip,r)
    if a.action=='baseline': print('Exact original R11 loader/RAM, 17 CPIO records including 8 early AArch64 modules verified.');return
    req(all((a.out,a.early,a.dtb,a.module_abi,a.module_abi_sha)),'matched completed kernel/ABI required')
    i=make_inputs(r,b,a.out,a.early,a.dtb,a.module_abi,a.module_abi_sha)
    if a.action=='inspect':print(json.dumps(i.lock,indent=2,sort_keys=True));return
    req(a.reviewed_lock and a.kit and not a.reviewed_lock.is_symlink(),'independently reviewed lock and new kit dir required');r.validate_lock(r.strict_json(r.read(a.reviewed_lock,32768)),i);r.write_kit(a.kit,b,i)
if __name__=='__main__':main()
