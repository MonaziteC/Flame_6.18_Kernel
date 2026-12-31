#!/usr/bin/env python3
"""Optional root-only C2 proof: add exactly one reviewed executable to R11.
No mount, flashing, SELinux rule/registration or system/persist changes.
"""
import argparse, hashlib, importlib.util, json, os, re, shutil, struct, subprocess
from pathlib import Path
SOURCE_SHA='a7bb8ccb35ca95fcebe492f6ca3fe43390f9a86090f1fe6f83a8fecfc2051235'
ROOT10='7eba7198b0a3dc5a881942973bba11bfc629b4951b2e2385728ede658720bcb4'
ROOT11='cbee76deca92dc292d0a350292afba577bbd901996eb7c8bea0ee6d7aab8c81f'
SIZE=941215744;BLK=4096;TIME=1798740200
NEW='/bin/flame_c2_probe';PARENT='/bin'
TARGET='vendor_Flame_R23-F25-Camera-SSC-R11-OPTIONAL-C2-PROOF.img'
NEW_INODE=3295;DIR_INODE=28;DIR_MAP=(1660,8269);DIR_MOD_BLOCK=8269
LABEL=b'u:object_r:vendor_file:s0\0'
MANIFEST_SHA='28f8fb66d30a470adc54c3baeb692f91d5257c20edacad49288da841517263da'  # exact reviewed ELF approved
OUTPUT_SHA='de743d2b6d080799cecf02640bd499903d28e0b7dfa2b6598604eb2786394419'
DELTAS={
 'r11-to-r11-c2.delta.bin':(246,1008600,'351f1fdfbaa87a2883df2df7d581bfadf7dec6fd5d0dff71d6a02f1277d3c88b'),
 'r11-c2-to-r11.delta.bin':(246,1008600,'1e98ec2a439f642b2bb60a23d83d28e4cd35d56677631ee6ac9ccf294640ca84'),
 'r10-to-r11-c2.delta.bin':(274,1123400,'0e1ed1cd0160467d6ee7fa1571fee9d9251c12b17abf9cc32c3b1a135ac5ff80'),
 'r11-c2-to-r10.delta.bin':(274,1123400,'0c98b62e7f8cdfc6c50a6bf393cb22f03818a58b9e89710dbe97fdf83169069e'),
}
def req(ok,msg):
    if not ok:raise RuntimeError(msg)
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def load_source(file):
    file=Path(file);req(file.is_file() and not file.is_symlink() and sha(file)==SOURCE_SHA,'reviewed R11 source lock')
    spec=importlib.util.spec_from_file_location('r11assemble_verified',file);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
    req(m.R10_SHA==ROOT10 and m.FROZEN_R11_SHA==ROOT11 and m.SIZE==SIZE,'base assembler locks')
    m.FROZEN_FS_WTIME=TIME;return m
def exact_image(A,p,digest):
    p=A.local_file(p);req(p.stat().st_size==SIZE and sha(p)==digest,'exact raw digest/size');return p
def verify_elf(A,manifest,elf):
    m=A.local_file(manifest);raw=m.read_bytes();digest=hashlib.sha256(raw).hexdigest()
    req(MANIFEST_SHA and digest==MANIFEST_SHA,'no exact reviewed ELF manifest; build not authorized')
    v=json.loads(raw,object_pairs_hook=A.no_duplicate_object)
    req(set(v)=={'schema','r10_sha256','r11_sha256','offline_fs_wtime','new_path','elf_bytes','elf_sha256','build_id','needed','interp','dependency_sha256'},'exact manifest fields')
    req(v['schema']=='flame-f25-r11-optional-c2-proof-v1' and v['r10_sha256']==ROOT10 and v['r11_sha256']==ROOT11 and v['offline_fs_wtime']==TIME and v['new_path']==NEW,'manifest locks')
    f=A.local_file(elf);b=f.read_bytes()
    req(type(v['elf_bytes']) is int and 0<v['elf_bytes']<=16*1024*1024 and len(b)==v['elf_bytes'] and A.h(b)==v['elf_sha256'],'exact approved local ELF')
    req(b[:6]==b'\x7fELF\x02\x01' and len(b)>=64 and struct.unpack_from('<HH',b,16)==(3,183),'expected aarch64 dynamic PIE executable')
    out=subprocess.check_output(['readelf','-W','-d','-l','-n',str(f)],text=True)
    need=re.findall(r'Shared library: \[([^\]]+)\]',out)
    buildids=re.findall(r'Build ID: ([0-9a-f]+)',out)
    req(v['needed']==need and len(set(need))==len(need) and 'Requesting program interpreter: '+v['interp'] in out,'ELF dependency/interpreter mismatch')
    req(v['build_id']==(buildids[0] if len(buildids)==1 else None) and len(buildids)<=1,'ELF build ID')
    req('BIND_NOW' in out and 'PIE' in out and 'GNU_RELRO' in out and not re.search(r'\((RPATH|RUNPATH)\)',out),'ELF hardening/namespace')
    req(re.search(r'GNU_STACK.* RW\s',out) and not re.search(r'LOAD.* RWE\s',out),'ELF W^X/NX')
    req(re.fullmatch(r'[a-zA-Z0-9_./@+-]+',str(f)),'debugfs path unsafe')
    return f,b,v,digest
def get_inventory(A,image):
    dirs,entries=A.inventory(image);paths=['/']+sorted(entries);stats=A.st(image,paths)
    ea=A.eavalues(image,stats);mapped=[p for p in paths if A.stmeta(stats[p])[1] in ('regular','directory')]
    maps=A.mapping(image,mapped)
    return dirs,entries,paths,stats,ea,mapped,maps
def dir_entries_from_block(image):
    # Parse actual ext4 dirent records, including unused/dead slack; enforce
    # no previous dir entries moved or changed besides rec_len split of one.
    out={}
    with image.open('rb') as f:
        for block in DIR_MAP:
            f.seek(block*BLK);b=f.read(BLK);off=0;rows=[]
            while off<BLK:
                ino,rec,nlen,typ=struct.unpack_from('<IHBB',b,off)
                req(rec>=8 and rec%4==0 and off+rec<=BLK and nlen<=rec-8,'bad dirent')
                rows.append((off,ino,rec,nlen,typ,b[off+8:off+8+nlen]))
                off+=rec
            out[block]=rows
    return out
def check_dirent(base,target):
    before,after=dir_entries_from_block(base),dir_entries_from_block(target)
    req(before[DIR_MAP[0]]==after[DIR_MAP[0]],'first /bin directory block changed')
    old,new=before[DIR_MOD_BLOCK],after[DIR_MOD_BLOCK];p=NEW.rsplit('/',1)[1].encode()
    added=[r for r in new if r[1] and r[5]==p];req(len(added)==1,'exactly one new dirent')
    off,ino,rec,nlen,typ,name=added[0];req(ino==NEW_INODE and nlen==len(p) and typ==1,'new dirent identity')
    oldlive=[(o,i,n,t,s) for o,i,r,n,t,s in old if i]
    newlive=[(o,i,n,t,s) for o,i,r,n,t,s in new if i and s!=p]
    req(oldlive==newlive,'existing /bin dirent position/identity changed')
    # Actual frozen insertion split last entry at 244, record length3852
    # to24 and appended one regular entry at268. Verify ALL raw bytes,
    # including previously unused slack and first directory block.
    with base.open('rb') as a,target.open('rb') as z:
        a.seek(DIR_MOD_BLOCK*BLK);z.seek(DIR_MOD_BLOCK*BLK)
        x=bytearray(a.read(BLK));y=z.read(BLK)
        req(struct.unpack_from('<IHBB',x,244)==(3280,3852,13,1),'original last directory entry')
        struct.pack_into('<H',x,248,24)
        struct.pack_into('<IHBB',x,268,3295,3828,14,1)
        x[276:290]=p
        req(x==y,'directory block contains anything besides actual exact single split+new dirent')
        a.seek(DIR_MAP[0]*BLK);z.seek(DIR_MAP[0]*BLK)
        req(a.read(BLK)==z.read(BLK),'first directory block raw changed')
def verify_optional(A,r11,target,inv,b):
    dirs,entries,paths,stats,ea,mapped,maps=inv
    nd,ne,np,ns,na,nm,nmap=get_inventory(A,target)
    req(set(nd)==set(dirs) and set(ne)==set(entries)|{NEW},'one new path only')
    req({p:n for p,n in ne.items() if p!=NEW}==entries,'old directory entries unchanged')
    req(set(nmap)==set(maps)|{NEW} and {p:nmap[p] for p in maps}==maps,'all existing inode maps unchanged')
    req({p:ns[p] for p in paths}==stats,'all old inode stats exact including parent')
    req({p:v for p,v in na.items() if not p.startswith(NEW+' ')}==ea,'old xattrs exact')
    req(na[NEW+' security.selinux']==LABEL and A.attrs(ns[NEW])=={'security.selinux':'26'},'new exact generic xattr only')
    req(A.stmeta(ns[NEW])[:9]==(str(NEW_INODE),'regular','0755','0x80000','0','2000','0',str(len(b)),'1'),'new inode ownership/type/flags/size')
    req(A.cat(target,NEW)==b,'whole new executable byte readback')
    check_dirent(r11,target)
    blockmap=set(nmap[NEW]);oldblocks={x for z in maps.values() for x in z}
    req(blockmap and not blockmap&oldblocks and len(blockmap)==len(nmap[NEW]),'new allocation collides with old data')
    for p,h in A.PROTECTED.items():req(A.h(A.cat(target,p))==h,('protected payload',p))
    return oldblocks-{DIR_MOD_BLOCK},dict(paths=len(np),existing_paths=len(paths),ea=len(na),old_ea=len(ea),maps=len(nmap),new_inode=NEW_INODE,new_blocks=len(blockmap))
def write_one(A,dest,elf,b,out):
    # Standard inode allocation and label; no recreation or chmod of prior
    # entries, no special executable context and no policy mutation.
    label=out/'label.bin'
    with label.open('xb') as f:f.write(LABEL)
    req(re.fullmatch(r'[a-zA-Z0-9_./@+-]+',str(label)),'debugfs path unsafe')
    cmds=[f'write {elf} {NEW}',f'set_inode_field {NEW} mode 0100755',
          f'set_inode_field {NEW} uid 0',f'set_inode_field {NEW} gid 2000']
    for field in ('atime','ctime','mtime','crtime'):cmds.append(f'set_inode_field {NEW} {field} @{TIME}')
    cmds.append(f'ea_set -f {label} {NEW} security.selinux')
    r=A.rows_from(A.run(dest,cmds,True),cmds)
    req(r[cmds[0]].strip()==f'Allocated inode: {NEW_INODE}','exact new inode allocation')
    for cmd in cmds[1:]:req(not r[cmd].strip(),('unexpected command result',cmd,r[cmd]))
    req(A.cat(dest,NEW)==b,'new payload readback')
def main():
    p=argparse.ArgumentParser(__doc__)
    for name in ('r10','r11','r11-assembly-source','manifest','elf'):p.add_argument('--'+name,type=Path,required=True)
    modes=p.add_mutually_exclusive_group();modes.add_argument('--build',action='store_true');modes.add_argument('--verify-existing',action='store_true');p.add_argument('--dest',type=Path);p.add_argument('--out',type=Path)
    a=p.parse_args();A=load_source(a.r11_assembly_source)
    r10=exact_image(A,a.r10,ROOT10);r11=exact_image(A,a.r11,ROOT11)
    req(not r10.samefile(r11),'base alias')
    elf,b,v,mhash=verify_elf(A,a.manifest,a.elf)
    req(not elf.samefile(r11) and not elf.samefile(r10),'elf/base alias')
    inv=get_inventory(A,r11);dirs,ent,paths,stats,ea,mapped,maps=inv
    deps=v['dependency_sha256']
    req(set(deps)=={n for n in v['needed'] if '/lib64/'+n in ent} and set(v['needed'])-set(deps)=={'liblog.so','libm.so','libc.so'},'exact existing vendor/public platform dependency set')
    for n,h in deps.items():
        pth='/lib64/'+n
        req(A.h(A.cat(r10,pth))==h==A.h(A.cat(r11,pth)),('actual dependency changed',n))
    req(NEW not in ent and A.stmeta(stats[PARENT])[:9]==('28','directory','0751','0x80000','0','2000','0','8192','3'),'exact existing parent')
    req(ea[PARENT+' security.selinux']==LABEL and maps[PARENT]==DIR_MAP,'parent exact label/mapping')
    # Verify same ordinary vendor label from real reference executables.
    for pth in ('/bin/checkpoint_gc','/bin/dumpsys','/bin/logwrapper','/bin/vndservice'):
        req(A.stmeta(stats[pth])[1:7]==('regular','0755','0x80000','0','2000','0') and ea[pth+' security.selinux']==LABEL,'ordinary executable metadata changed')
    fs=A.run(r11,['stats','ffi'])
    req('Free inode found: 3295' in fs and 'Free blocks:              6962' in fs and 'Free inodes:              34' in fs,'exact inode/free space pin')
    req((len(b)+BLK-1)//BLK+96<6962,'vendor filesystem capacity')
    A.fsck(r11);A.fsck(r10)
    print('Plan:',json.dumps(v,sort_keys=True),'new inode',NEW_INODE,'directory block',DIR_MOD_BLOCK,'existing paths',len(paths),'manifest SHA',mhash,flush=True)
    if not a.build and not a.verify_existing:
        req(a.dest is None and a.out is None,'plan does not accept output');return
    req(a.dest and a.out,'explicit output paths')
    if a.verify_existing:
        dest=exact_image(A,a.dest,OUTPUT_SHA);out=a.out.resolve(strict=True)
        req(out.is_dir() and not a.out.is_symlink() and not r11.samefile(dest) and not r10.samefile(dest),'read-only actual candidate/audit')
        A.fsck(dest)
    else:
        dest,out=A.new_path(a.dest),A.new_path(a.out)
        req(dest.name==TARGET and dest!=out and dest.parent!=out,'exact optional distinct target name')
        req(shutil.disk_usage(dest.parent).free>=895*1024*1024+96*1024*1024+len(b),'one clone plus host storage reserve')
        out.mkdir(mode=0o700);A.clone_sparse(r11,dest,SIZE,ROOT11)
        write_one(A,dest,elf,b,out)
        (out/'final-fsck.txt').write_text(A.fsck(dest))
    unchanged,summary=verify_optional(A,r11,dest,inv,b)
    targetsha=sha(dest)
    if OUTPUT_SHA:req(targetsha==OUTPUT_SHA,'frozen target SHA mismatch')
    # Direct R10 combined delta must allow exactly existing original six
    # revised sensor paths and one /bin directory block. Do not allow
    # additional changes to old data blocks.
    _,oldent,oldpaths,oldstats,oldea,oldmapped,oldmap=get_inventory(A,r10)
    req(set(oldent)==set(ent),'R10/R11 path identity')
    oldprotected={x for p,z in oldmap.items() if p not in A.FINAL_ALLOW for x in z}-{DIR_MOD_BLOCK}
    records=[]
    for source,srcsha,tag,protected in ((r11,ROOT11,'r11',unchanged),(r10,ROOT10,'r10',oldprotected)):
        delta_sets=[]
        for bs,ts,hs,ht,name in ((source,dest,srcsha,targetsha,tag+'-to-r11-c2.delta.bin'),(dest,source,targetsha,srcsha,'r11-c2-to-'+tag+'.delta.bin')):
            d=out/name
            if a.verify_existing:
                d=A.local_file(d)
                res=A.delta_replay(bs,ts,d,hs,ht)
                changed=set()
                with d.open('rb') as f:
                    while row:=f.read(BLK+4):changed.add(struct.unpack_from('<I',row)[0]//BLK)
                req(not changed&protected,'delta unchanged block protection')
            else:
                res,changed=A.delta_generate(bs,ts,d)
                req(res==A.delta_replay(bs,ts,d,hs,ht) and not changed&protected,'delta equality/unchanged block protection')
            if DELTAS:req((res['records'],res['bytes'],res['sha256'])==DELTAS[name],'frozen delta lock mismatch')
            delta_sets.append(changed);records.append(dict(name=name,**res));print(name,res,flush=True)
        req(delta_sets[0]==delta_sets[1],'forward/reverse changed set')
    req(sha(r10)==ROOT10 and sha(r11)==ROOT11,'source image mutated')
    result=dict(status='OPTIONAL_ROOT_DEBUG_LOCAL_C2_NOT_REGISTERED_OR_DEVICE_TESTED',r10_sha256=ROOT10,r11_sha256=ROOT11,target_sha256=targetsha,target_bytes=SIZE,manifest_sha256=mhash,new_elf=v,delta_records=records,**summary)
    if not a.verify_existing:(out/'audit.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(result,indent=2),flush=True)
if __name__=='__main__':main()
