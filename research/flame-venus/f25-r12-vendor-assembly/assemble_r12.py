#!/usr/bin/env python3
"""R12 source-stage: replace one reviewed existing C2 proof inode.
No clone or image write until exact revised ELF manifest/root review pinned.
"""
import argparse, hashlib, importlib.util, json, re, shutil, struct, subprocess
from pathlib import Path
R11_SHA='de743d2b6d080799cecf02640bd499903d28e0b7dfa2b6598604eb2786394419'
SOURCE_SHA='a7bb8ccb35ca95fcebe492f6ca3fe43390f9a86090f1fe6f83a8fecfc2051235'
SIZE=941215744; BLK=4096; TIME=1798742000
TARGET_NAME='vendor_Flame_R23-F25-Camera-SSC-R12-C2-PROBE-DIAGNOSTIC.img'
PATH='/bin/flame_c2_probe';OLD_ELF='037085f4bd9ba9de8249b8c6e9093a8242c8015010a060e611ebe200146ffe33'
LABEL=b'u:object_r:vendor_file:s0\0'
MANIFEST_SHA='2791219919436daa66f18701fd2992a79a7eb1fecd844b88e15750bf7c83a686' # exact reviewed revised ELF approved
OUTPUT_SHA='3af36e3bcd16db00ed597148ca0d18d6d75e3f94c21f51b1113bc8b696b2810b'
DELTAS={
 'r11-c2-to-r12.delta.bin':(248,1016800,'cc6a7f230f748efa7ecb6ddaa7779f3bb2f438edc624887b50850f84d13acf77'),
 'r12-to-r11-c2.delta.bin':(248,1016800,'4dcaa175cd55bd4d2b8acbdf0929657176c5495a9e2956f0800c6457ebaa0cac'),
}
PROTECTED_R11={
 '/bin/flame_ssc_gate':'afcf34fce1c8fc354229a79f0f65448ca4d791fd8f5f151bace47b4f340b40f4',
 '/bin/flame_sscrpcd':'417904a83448bf7a8750a93d37155a4635299bdf61967d617387c0dfa645801b',
 '/etc/init/init.flame618.rc':'9dd6df486b0b8974cc506d2a10b716b2b26c38cb2a9aa4dce9d7395d9ba2a52c',
 '/etc/init/vendor.sensors.sscrpcd.rc':'2a07db6c3869a7914d1da3963325ab64c5d2f280b72172b125ba65415346ff7d',
 '/etc/selinux/vendor_property_contexts':'a676d07ad5a01b2bb6166f8f407bca0ed058d1db4efd0e6ddadc92e6e42b28ae',
 '/lib64/sensors.ssc.so':'43dbed65fa9b79904b5fe45b934b836f6b765828290eaeb87faa914b810df049',
}
def req(ok,msg):
 if not ok:raise RuntimeError(msg)
def sha(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def source(p):
 req(p.is_file() and not p.is_symlink() and sha(p)==SOURCE_SHA,'exact reviewed R11 assembly source lock')
 spec=importlib.util.spec_from_file_location('r11_existing_inode',p);A=importlib.util.module_from_spec(spec);spec.loader.exec_module(A)
 req(A.SIZE==SIZE and A.BLK==BLK,'exact raw geometry')
 A.R10_SHA=R11_SHA # existing count_nonzero() source hash guard
 A.FROZEN_FS_WTIME=TIME
 return A
def audit_base(A,base):
 req(base.stat().st_size==SIZE and sha(base)==R11_SHA,'exact immutable R11 COMBINED base')
 dirs,entries=A.inventory(base);paths=['/']+sorted(entries);stats=A.st(base,paths);ea=A.eavalues(base,stats)
 mapped=[p for p in paths if A.stmeta(stats[p])[1] in ('regular','directory')];maps=A.mapping(base,mapped)
 req(len(paths)==3294 and len(ea)==3301 and len(mapped)==3006,'base full inventory pin')
 req(A.stmeta(stats[PATH])[:9]==('3295','regular','0755','0x80000','0','2000','0','982000','1'),'exact existing probe inode/mode/owner/flags')
 req(A.attrs(stats[PATH])=={'security.selinux':'26'} and ea[PATH+' security.selinux']==LABEL,'exact generic label')
 req(A.h(A.cat(base,PATH))==OLD_ELF,'old reviewed proof bytes')
 for p,h in {**A.PROTECTED,**PROTECTED_R11}.items():req(A.h(A.cat(base,p))==h,('protected R11 payload',p))
 A.fsck(base)
 return dirs,entries,paths,stats,ea,mapped,maps
def load_candidate(A,manifest,elf,base,entries):
 req(MANIFEST_SHA is not None,'no reviewed exact R12 ELF manifest; no image build authorized')
 mf=A.local_file(manifest);raw=mf.read_bytes();req(A.h(raw)==MANIFEST_SHA,'manifest exact reviewed lock')
 m=json.loads(raw,object_pairs_hook=A.no_duplicate_object)
 req(set(m)=={'schema','r11_sha256','offline_fs_wtime','path','bytes','sha256','build_id','needed','interp','dependency_sha256'},'exact manifest fields')
 req(m['schema']=='flame-f25-r12-existing-c2-probe-v1' and m['r11_sha256']==R11_SHA and m['offline_fs_wtime']==TIME and m['path']==PATH,'manifest scope')
 f=A.local_file(elf);req(not f.samefile(base) and not mf.samefile(f),'candidate input alias')
 b=f.read_bytes();req(type(m['bytes']) is int and 0<m['bytes']<=16*1024*1024 and len(b)==m['bytes'] and A.h(b)==m['sha256']!=OLD_ELF,'exact revised ELF lock')
 req(b[:6]==b'\x7fELF\x02\x01' and len(b)>=64 and struct.unpack_from('<HH',b,16)==(3,183),'AArch64 PIE ELF')
 out=subprocess.check_output(['readelf','-W','-d','-l','-n',str(f)],text=True)
 needed=re.findall(r'Shared library: \[([^\]]+)\]',out);ids=re.findall(r'Build ID: ([0-9a-f]+)',out)
 req(needed==m['needed'] and len(needed)==len(set(needed)) and 'Requesting program interpreter: '+m['interp'] in out and m['interp']=='/system/bin/linker64' and m['build_id']==(ids[0] if len(ids)==1 else None) and len(ids)<=1,'reviewed ELF namespace/dependency/BuildID')
 req('BIND_NOW' in out and 'PIE' in out and 'GNU_RELRO' in out and re.search(r'GNU_STACK.* RW\s',out) and not re.search(r'LOAD.* RWE\s',out) and not re.search(r'\((RPATH|RUNPATH)\)',out),'ELF hardening')
 deps=m['dependency_sha256'];req(set(deps)=={i for i in needed if '/lib64/'+i in entries},'all existing vendor direct dependencies pinned')
 req(set(needed)-set(deps)<={'liblog.so','libm.so','libc.so','libdl.so'},'unreviewed platform dependency')
 for n,h in deps.items():req(A.h(A.cat(base,'/lib64/'+n))==h,('actual dependency SHA',n))
 return m,b
def verify(A,base,target,inv,b):
 dirs,ent,paths,oldstats,ea,allmap,oldmaps=inv
 nd,ne=A.inventory(target);req(set(nd)==set(dirs) and set(ne)==set(ent),'no added/removed path or directory')
 for p,v in ent.items():
  if p==PATH:req(v[:4]==ne[p][:4],'probe inode/name/mode/owner change')
  else:req(v==ne[p],('unchanged entry',p))
 newstats=A.st(target,paths);newmaps=A.mapping(target,allmap)
 req(A.eavalues(target,newstats)==ea,'old raw xattrs all exact')
 for p in paths:
  if p==PATH:A.check_invariants(oldstats[p],newstats[p]);req(A.cat(target,p)==b,'exact revised ELF readback')
  else:
   req(newstats[p]==oldstats[p],('old stat changed',p))
   if p in oldmaps:req(newmaps[p]==oldmaps[p],('old map changed',p))
 for p,h in {**A.PROTECTED,**PROTECTED_R11}.items():req(A.h(A.cat(target,p))==h,('protected R11 payload',p))
 A.fsck(target)
 return A.unmodified_blocks(oldstats,oldmaps,{PATH}),dict(paths=len(paths),directories=len(dirs),xattrs=len(ea),maps=len(allmap),modified_paths=1,preserved_inode=3295)
def main():
 p=argparse.ArgumentParser(__doc__)
 p.add_argument('--base',type=Path,required=True);p.add_argument('--r11-assembly-source',type=Path,required=True)
 modes=p.add_mutually_exclusive_group(required=True);modes.add_argument('--audit-base',action='store_true');modes.add_argument('--plan',action='store_true');modes.add_argument('--build',action='store_true');modes.add_argument('--verify-existing',action='store_true')
 for k in ('manifest','elf','dest','out'):p.add_argument('--'+k,type=Path)
 p.add_argument('--reserve-mib',type=int,default=96);a=p.parse_args();A=source(a.r11_assembly_source);base=A.local_file(a.base)
 inv=audit_base(A,base);blocks=A.count_nonzero(base)
 print('R11 exact existing probe inode3295/old SHA/label/full catalog/fsck PASS. Actual nonzero blocks',blocks,flush=True)
 if a.audit_base:
  req(a.manifest is None and a.elf is None and a.dest is None and a.out is None,'read-only base audit no payload/output');return
 req(a.manifest and a.elf,'exact revised ELF manifest + input required')
 m,b=load_candidate(A,a.manifest,a.elf,base,inv[1])
 print('Reviewed candidate plan',json.dumps(m,sort_keys=True),flush=True)
 if a.plan:
  req(a.dest is None and a.out is None,'plan creates no output');return
 req(a.dest and a.out,'explicit output paths')
 if a.verify_existing:
  req(OUTPUT_SHA and DELTAS,'freeze actual built target first');dest=A.local_file(a.dest);out=a.out.resolve(strict=True)
  req(out.is_dir() and not a.out.is_symlink() and not base.samefile(dest),'existing distinct raw/audit')
 else:
  req(a.reserve_mib>=64,'host reserve');dest,out=A.new_path(a.dest),A.new_path(a.out)
  req(dest.name==TARGET_NAME and dest!=out and dest.parent!=out,'exact distinct new raw')
  req(shutil.disk_usage(dest.parent).free>=blocks*BLK+a.reserve_mib*1024*1024+len(b),'one clone/reserve only')
  out.mkdir(mode=0o700)
  req(A.clone_sparse(base,dest,SIZE,R11_SHA)==blocks,'exact sparse clone')
  dirs,ent,paths,stats,ea,mapped,maps=inv
  A.install_existing(dest,{PATH:b},stats,maps,paths,ea,mapped,out)
 protected,summary=verify(A,base,dest,inv,b)
 target=sha(dest)
 if OUTPUT_SHA:req(target==OUTPUT_SHA,'frozen exact target')
 records=[];sets=[]
 for bs,ts,hs,ht,n in ((base,dest,R11_SHA,target,'r11-c2-to-r12.delta.bin'),(dest,base,target,R11_SHA,'r12-to-r11-c2.delta.bin')):
  d=out/n
  if a.verify_existing:
   d=A.local_file(d);r=A.delta_replay(bs,ts,d,hs,ht);changed=set()
   with d.open('rb') as f:
    while row:=f.read(BLK+4):changed.add(struct.unpack_from('<I',row)[0]//BLK)
  else:
   r,changed=A.delta_generate(bs,ts,d);req(r==A.delta_replay(bs,ts,d,hs,ht),'exact replay')
  req(not changed&protected,'old protected file/dir data block touched')
  if DELTAS:req((r['records'],r['bytes'],r['sha256'])==DELTAS[n],'frozen delta')
  records.append(dict(name=n,**r));sets.append(changed);print(n,r,flush=True)
 req(sets[0]==sets[1] and sha(base)==R11_SHA,'matching delta sets and immutable source')
 report=dict(status='R12_LOCAL_C2_DIAGNOSTIC_OFFLINE_ONLY',base_sha256=R11_SHA,target_sha256=target,target_bytes=SIZE,manifest_sha256=MANIFEST_SHA,candidate=m,deltas=records,**summary)
 if not a.verify_existing:(out/'audit.json').write_text(json.dumps(report,indent=2)+'\n')
 print(json.dumps(report,indent=2),flush=True)
if __name__=='__main__':main()
