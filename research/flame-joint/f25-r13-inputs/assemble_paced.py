#!/usr/bin/env python3
"""Offline, single existing inode replacement for the reviewed split/paced AVC ELF on R11. No device or registration."""
import argparse,hashlib,importlib.util,json,re,shutil,struct,subprocess,tempfile
from pathlib import Path
from block_delta import BLOCK,records,req,emit
from recover_inputs import R11,SIZE,publish_dir
HIST="ccc1e3693a801e9d7621f583d177ea718570e2952a2f0f3369af250bcaedf924"
MANIFEST="2791219919436daa66f18701fd2992a79a7eb1fecd844b88e15750bf7c83a686"
ELF="ea328f004ce60a9a8b036c2987bdf2e86a9833a7e28075e38b526bf564d1ad21"
KERNEL="6.18.39-4k-g3dd93d5f1d92-dirty-f25-r12-ssc-venus"
def hs(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def resolve_tools(repository):
    dep=repository/'research/flame-venus/f25-r12-vendor-assembly/assemble_r12.py'
    req(dep.is_file() and not dep.is_symlink() and hs(dep)==HIST,'wrong audit base source')
    spec=importlib.util.spec_from_file_location('flame_r12_audit',dep)
    B=importlib.util.module_from_spec(spec);spec.loader.exec_module(B)
    A=B.source(repository/'research/flame-sensors/f25-r11-vendor-base-assembly/assemble.py')
    old=dep.parent/'manifest.json';req(hs(old)==MANIFEST,'wrong frozen R12 link input manifest')
    return A,B,json.loads(old.read_bytes(),object_pairs_hook=A.no_duplicate_object)
def elf_checks(A,B,m,path,base,entries):
    p=A.local_file(path);b=p.read_bytes()
    req(len(b)==994680 and hashlib.sha256(b).hexdigest()==ELF,'exact reviewed paced ELF required')
    req(b[:6]==b'\x7fELF\x02\x01' and struct.unpack_from('<HH',b,16)==(3,183),'expected AArch64 PIE')
    req(KERNEL.encode()+b'\x00' in b and b'/data/local/tmp/flame-r12-native-c2.proof\x00' in b,'kernel/receipt mismatch')
    out=subprocess.check_output(['readelf','-W','-d','-l','-n',str(p)],text=True)
    needed=re.findall(r'Shared library: \[([^\]]+)\]',out)
    req(needed==m['needed'] and len(needed)==len(set(needed)) and 'Requesting program interpreter: /system/bin/linker64' in out and not re.search(r'Build ID: ',out),'different Android linker/ABI')
    req('BIND_NOW' in out and 'PIE' in out and 'GNU_RELRO' in out and re.search(r'GNU_STACK.* RW\s',out) and not re.search(r'LOAD.* RWE\s',out) and not re.search(r'\((RPATH|RUNPATH)\)',out),'ELF hardening regression')
    deps=m['dependency_sha256']
    req(set(deps)=={n for n in needed if '/lib64/'+n in entries} and set(needed)-set(deps)=={'liblog.so','libm.so','libc.so'},'unknown vendor/platform dependency')
    for n,want in deps.items():req(A.h(A.cat(base,'/lib64/'+n))==want,f'wrong vendor DSO {n}')
    return b
def camera_payload(A,repo,base,inv,elf):
    src=repo/'research/flame-camera/f25-r12-combined-vendor/assemble.py'; mf=src.parent/'manifest.json'
    req(src.is_file() and not src.is_symlink() and hs(src)=="e55bfd61de2c5909839e278a6e114cb9bda182f5d7ddf172bd1247ee195b179a",'camera audit source mismatch')
    req(mf.is_file() and not mf.is_symlink() and hs(mf)=="fa272d159be1e25fe61366eb77fc33229472211868bacfe929ab668af344e802",'camera audit manifest mismatch')
    spec=importlib.util.spec_from_file_location('flame_camera_prior',src); C=importlib.util.module_from_spec(spec);spec.loader.exec_module(C)
    elf=A.local_file(elf)
    req(A.stmeta(inv[3][C.PATH])[:9]==('3285','regular','0644','0x80000','0','0','0',str(C.OLD_SIZE),'1'),'old camera inode')
    req(A.attrs(inv[3][C.PATH])=={'security.selinux':'26'} and inv[4][C.PATH+' security.selinux']==C.LABEL and inv[6][C.PATH]==tuple(range(132621,132960)),'camera source byte layout/label')
    req(A.h(A.cat(base,C.PATH))==C.OLD,'wrong old camera')
    m,b=C.candidate(A,elf,mf,base,inv)
    return C.PATH,b

def verify_payloads(A,B,base,dest,inv,payloads):
    if len(payloads)==1:return B.verify(A,base,dest,inv,payloads[B.PATH])
    req(set(payloads)=={B.PATH,'/lib64/libcamera.so'},'unexpected allowed path set')
    dirs,entries,paths,stats,ea,mapped,maps=inv
    newdirs,newentries=A.inventory(dest);req(set(newdirs)==set(dirs) and set(newentries)==set(entries),'directory/path drift')
    newstats=A.st(dest,paths);newmaps=A.mapping(dest,mapped);req(A.eavalues(dest,newstats)==ea,'raw xattrs drift')
    for n in entries:
        if n in payloads:req(entries[n][:4]==newentries[n][:4],f'target metadata changed {n}')
        else:req(entries[n]==newentries[n],f'old entry changed {n}')
    for n in paths:
        if n in payloads:
            A.check_invariants(stats[n],newstats[n]);req(A.cat(dest,n)==payloads[n],f'target readback {n}')
        else:
            req(stats[n]==newstats[n],f'old stat changed {n}')
            if n in maps:req(maps[n]==newmaps[n],f'old map changed {n}')
    for n,h in {**A.PROTECTED,**B.PROTECTED_R11}.items():
        if n not in payloads:req(A.h(A.cat(dest,n))==h,f'protected hash changed {n}')
    A.fsck(dest)
    return A.unmodified_blocks(stats,maps,set(payloads)),dict(paths=len(paths),directories=len(dirs),xattrs=len(ea),maps=len(mapped),modified_paths=2,preserved_inodes=[3285,3295])
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('repository',type=Path);p.add_argument('r11',type=Path);p.add_argument('paced_elf',type=Path);p.add_argument('--reviewed-camera',type=Path,help='Optional exact separately reviewed A3 libcamera.so. No substitution.');p.add_argument('--output',type=Path,help='Fresh private dir; not passing --output is read-only plan');p.add_argument('--expected-output-sha256',help='Require a previously reviewed full raw digest')
    a=p.parse_args();A,B,m=resolve_tools(a.repository);base=A.local_file(a.r11);inv=B.audit_base(A,base)
    payloads={B.PATH:elf_checks(A,B,m,a.paced_elf,base,inv[1])}
    if a.reviewed_camera:
        name,data=camera_payload(A,a.repository,base,inv,a.reviewed_camera);payloads[name]=data
    print('R11 full offline ext4/labels and target ELF/ABI gate PASS',flush=True)
    if not a.output:return
    final=a.output;req(final.parent.is_dir() and not final.exists() and not final.is_symlink(),'fresh output dir required')
    req(shutil.disk_usage(final.parent).free>SIZE+128*1024*1024,'not enough isolated output space; will not delete anything')
    with tempfile.TemporaryDirectory(dir=final.parent) as w:
        bundle=Path(w)/'bundle';bundle.mkdir(mode=0o700);audit=bundle/'audit';audit.mkdir()
        dest=bundle/'vendor-local-paced.img'; count=A.count_nonzero(base)
        req(A.clone_sparse(base,dest,SIZE,R11)==count,'clone mismatch')
        dirs,entries,paths,stats,ea,mapped,maps=inv
        A.install_existing(dest,payloads,stats,maps,paths,ea,mapped,audit)
        protect,summary=verify_payloads(A,B,base,dest,inv,payloads); new=hs(dest)
        req(a.expected_output_sha256 is None or a.expected_output_sha256==new,'rebuild differs from frozen target')
        with base.open('rb') as br,dest.open('rb') as tr: r=emit(br,tr,SIZE,R11,new,bundle)
        delta_sets=[]
        for name in ('forward.delta.bin','inverse.delta.bin'):
            with (bundle/name).open('rb') as f: blocks={off//BLOCK for off,_ in records(f,SIZE)}
            req(not blocks&protect,'old data blocks unexpectedly modified');delta_sets.append(blocks)
        req(delta_sets[0]==delta_sets[1] and hs(base)==R11,'base or delta set mismatch')
        r.update(summary);r.update({'status':'OFFLINE_LOCAL_PACED_C2_PLUS_AGC' if a.reviewed_camera else 'OFFLINE_LOCAL_PACED_C2_ONLY','component_sha256':ELF,'kernel_release_required':KERNEL,'modified_payloads':{name:A.h(b) for name,b in payloads.items()},'public_codec2_registered':False,'camera_unchanged_from_r11':not a.reviewed_camera,'device_tested':False})
        (bundle/'receipt.json').write_text(json.dumps(r,indent=2,sort_keys=True)+'\n')
        req(not final.exists() and not final.is_symlink(),'destination changed');publish_dir(bundle,final)
        print(json.dumps(r,indent=2,sort_keys=True))
if __name__=='__main__':main()
