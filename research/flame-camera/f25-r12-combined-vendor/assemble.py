#!/usr/bin/env python3
"""Exact R12 camera-only alternate using recoverable C2-only raw space.

Never modify R11; old C2 forward+inverse deltas and audit remain immutable.
Preflight only unless explicit --build after review. Failure reconstructs old
raw in the same allocation. For interruption, --recover uses pinned R11/delta.
"""
import argparse, hashlib, importlib.util, json, os, re, shutil, struct, subprocess, sys
from pathlib import Path
P=Path(__file__).resolve().parent
SIZE=941215744; BLK=4096; TIME=1798742000
R11='de743d2b6d080799cecf02640bd499903d28e0b7dfa2b6598604eb2786394419'
R12='3af36e3bcd16db00ed597148ca0d18d6d75e3f94c21f51b1113bc8b696b2810b'
R11_SOURCE='a7bb8ccb35ca95fcebe492f6ca3fe43390f9a86090f1fe6f83a8fecfc2051235'
R12_SOURCE='ccc1e3693a801e9d7621f583d177ea718570e2952a2f0f3369af250bcaedf924'
PATH='/lib64/libcamera.so'
OLD='78a3875103361d03bf6ae0d3d89846a609d350c7d658703f17b2148ce14392b0'
NEW='aa68808681fd3faea2f22423925bf0647bb219c323a45a076a0411c4b1792f58'
OLD_SIZE=1388312; NEW_SIZE=1398560
OLD_NAME='vendor_Flame_R23-F25-Camera-SSC-R12-C2-PROBE-DIAGNOSTIC.img'
NEW_NAME='vendor_Flame_R23-F25-Camera-SSC-R12-C2-CAMERA-DIAGNOSTIC.img'
LABEL=b'u:object_r:vendor_file:s0\0'
FORWARD='cc6a7f230f748efa7ecb6ddaa7779f3bb2f438edc624887b50850f84d13acf77'
INVERSE='4dcaa175cd55bd4d2b8acbdf0929657176c5495a9e2956f0800c6457ebaa0cac'
NEEDED=['libcamera-base.so','libcrypto.so','libc++_shared.so','libdl.so','libc.so']
C2_PATH='/bin/flame_c2_probe'
C2_SHA='633c8df48e1f252a29c977a8387cba90878456e980176c2d04c76e0bebc35c66'
MANIFEST_SHA='fa272d159be1e25fe61366eb77fc33229472211868bacfe929ab668af344e802' # exact A3 ABI reviewed and parent GO

def req(ok,msg):
    if not ok: raise RuntimeError(msg)
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def module(path,pin,name):
    req(path.is_file() and not path.is_symlink() and sha(path)==pin,('reviewed source',path))
    sp=importlib.util.spec_from_file_location(name,path)
    o=importlib.util.module_from_spec(sp);sp.loader.exec_module(o);return o
def sync_dir(p):
    fd=os.open(p,os.O_RDONLY|os.O_DIRECTORY)
    try:os.fsync(fd)
    finally:os.close(fd)
def durable_json(p,iname):
    t=p.with_name(p.name+'.tmp')
    req(not t.exists() and not t.is_symlink(),'journal temporary exists')
    with t.open('x') as f:
        json.dump(iname,f,indent=2);f.write('\n');f.flush();os.fsync(f.fileno())
    os.replace(t,p);sync_dir(p.parent)
def records(A,path,pin):
    req(path.is_file() and not path.is_symlink() and path.stat().st_size==248*4100 and sha(path)==pin,'retained old delta pin')
    data={};last=-1
    with path.open('rb') as f:
        while b:=f.read(BLK+4):
            req(len(b)==BLK+4,'partial delta')
            off=struct.unpack_from('<I',b)[0]
            req(off%BLK==0 and last<off<=SIZE-BLK,'delta record offset')
            data[off]=b[4:];last=off
    req(len(data)==248,'delta count');return data
def stream(base,patch):
    with base.open('rb') as f:
        for off in range(0,SIZE,BLK):
            b=f.read(BLK);req(len(b)==BLK,'base short read')
            if off in patch:
                req(b!=patch[off],('old delta unchanged block',off))
                b=patch[off]
            yield off,b
        req(not f.read(1),'base trailing bytes')
def check_virtual(base,patch,expected):
    h=hashlib.sha256()
    for off,b in stream(base,patch):h.update(b)
    req(h.hexdigest()==expected,'reconstruct exact original C2 raw')
def reconstruct(A,base,patch,dest):
    req(dest.is_file() and not dest.is_symlink() and not base.samefile(dest) and dest.stat().st_size==SIZE,'existing recovery destination only')
    dig=hashlib.sha256()
    with dest.open('r+b',buffering=0) as f:
        buf=bytearray()
        for off,b in stream(base,patch):
            dig.update(b);buf.extend(b)
            if len(buf)==1024*1024:
                req(f.write(buf)==len(buf),'reconstruct write');buf.clear()
        if buf:req(f.write(buf)==len(buf),'reconstruct tail')
        req(dig.hexdigest()==R12 and f.tell()==SIZE,'reconstruction source exact')
        os.fsync(f.fileno())
    req(sha(dest)==R12,'restored C2 raw SHA');A.fsck(dest)
def inventory(A,img):
    dirs,ent=A.inventory(img);paths=['/']+sorted(ent);stats=A.st(img,paths);ea=A.eavalues(img,stats)
    mapped=[p for p in paths if A.stmeta(stats[p])[1] in ('regular','directory')]
    maps=A.mapping(img,mapped)
    req((len(paths),len(dirs),len(ea),len(mapped))==(3294,366,3301,3006),'full inventory pin')
    return dirs,ent,paths,stats,ea,mapped,maps
def old_inventory(A,base):
    req(sha(base)==R12 and base.stat().st_size==SIZE,'exact original C2 raw')
    i=inventory(A,base);s=i[3];ea=i[4];maps=i[6]
    req(A.stmeta(s[PATH])[:9]==('3285','regular','0644','0x80000','0','0','0',str(OLD_SIZE),'1'),'old camera inode')
    req(A.attrs(s[PATH])=={'security.selinux':'26'} and ea[PATH+' security.selinux']==LABEL,'old camera label')
    req(maps[PATH]==tuple(range(132621,132960)),'old exact extent')
    req(A.h(A.cat(base,PATH))==OLD and A.h(A.cat(base,C2_PATH))==C2_SHA,'old camera+C2 payload')
    A.fsck(base);return i
def candidate(A,elf,manifest,orig,inv):
    raw=manifest.read_bytes();m=json.loads(raw,object_pairs_hook=A.no_duplicate_object)
    req(set(m)=={'schema','r12_sha256','path','inode','old_sha256','old_bytes','sha256','bytes','needed','consumer_sha256','dependency_sha256'},'manifest fields')
    req(m['schema']=='flame-f25-r12-camera-only-v1' and m['r12_sha256']==R12 and m['path']==PATH and m['inode']==3285 and m['old_sha256']==OLD and m['old_bytes']==OLD_SIZE and m['sha256']==NEW and m['bytes']==NEW_SIZE and m['needed']==NEEDED,'manifest scope pin')
    b=elf.read_bytes()
    req(len(b)==NEW_SIZE and A.h(b)==NEW and b[:6]==b'\x7fELF\x02\x01' and struct.unpack_from('<HH',b,16)==(3,183),'actual reviewed AArch64 DSO')
    out=subprocess.check_output(['readelf','-W','-d','-l',str(elf)],text=True)
    req(re.findall(r'Shared library: \[([^\]]+)\]',out)==NEEDED and re.findall(r'Library soname: \[([^\]]+)\]',out)==['libcamera.so'],'exact DSO needed/soname')
    req('BIND_NOW' in out and 'GNU_RELRO' in out and re.search(r'GNU_STACK.* RW\s',out) and not re.search(r'LOAD.* RWE\s',out) and not re.search(r'\((RPATH|RUNPATH)\)',out),'DSO hardening')
    deps=m['dependency_sha256'];cons=m['consumer_sha256']
    req(set(deps)=={n for n in NEEDED if '/lib64/'+n in inv[1]} and set(NEEDED)-set(deps)<={'libdl.so','libc.so'},'actual vendor dependency whitelist')
    for n,h in deps.items():req(A.h(A.cat(orig,'/lib64/'+n))==h,('direct dependency',n))
    req(cons and '/lib64/hw/camera.msmnile.so' in cons,'actual consumer manifest')
    for p,h in cons.items():req(p in inv[1] and A.h(A.cat(orig,p))==h,('consumer/IPA pin',p))
    return m,b
def verify(A,target,old,b):
    nd,ne,np,ns,na,nm,nmaps=inventory(A,target)
    d,e,p,s,a,m,maps=old
    req(set(nd)==set(d) and set(ne)==set(e) and np==p and na==a and nm==m,'all original paths/dirs/EA/maps set')
    for k,v in e.items():
        if k==PATH:req(v[:4]==ne[k][:4],'existing camera entry metadata')
        else:req(v==ne[k],('unchanged entry',k))
    for k in p:
        if k==PATH:A.check_invariants(s[k],ns[k]);req(A.cat(target,k)==b,'exact revised camera image payload')
        else:
            req(s[k]==ns[k],('unchanged stat',k))
            if k in maps:req(maps[k]==nmaps[k],('unchanged map',k))
    req(A.h(A.cat(target,C2_PATH))==C2_SHA,'original C2 probe unchanged')
    A.fsck(target)
    return A.unmodified_blocks(s,maps,{PATH})
def compare_virtual(A,base,oldpatch,target,out,protected,target_sha):
    """Generate both camera-only deltas against virtual exact original R12."""
    fw=out/'r12-c2-to-r12-camera.delta.bin';rv=out/'r12-camera-to-r12-c2.delta.bin'
    hs=hashlib.sha256();ht=hashlib.sha256();changed=set()
    with fw.open('xb') as f,rv.open('xb') as r,target.open('rb') as t:
        for off,a in stream(base,oldpatch):
            b=t.read(BLK);req(len(b)==BLK,'camera target short read');hs.update(a);ht.update(b)
            if a!=b:
                req(off//BLK not in protected,('unchanged file/dir data touched',off))
                changed.add(off//BLK);f.write(struct.pack('<I',off)+b);r.write(struct.pack('<I',off)+a)
        req(not t.read(1) and hs.hexdigest()==R12 and ht.hexdigest()==target_sha,'virtual camera delta source/target')
    # Second independent full streaming equality in both directions.
    def load(p):
        d={};previous=-1
        with p.open('rb') as f:
            while row:=f.read(BLK+4):
                req(len(row)==BLK+4,'partial output delta');o=struct.unpack_from('<I',row)[0]
                req(o%BLK==0 and previous<o<=SIZE-BLK,'output delta order');previous=o;d[o]=row[4:]
        return d
    fwd,rev=load(fw),load(rv)
    req(set(fwd)==set(rev)=={i*BLK for i in changed},'camera forward/inverse records')
    hs=hashlib.sha256();ht=hashlib.sha256()
    with target.open('rb') as t:
        for off,a in stream(base,oldpatch):
            b=t.read(BLK);req(fwd.get(off,a)==b and rev.get(off,b)==a,'direct camera replay equality')
            hs.update(rev.get(off,b));ht.update(fwd.get(off,a))
    req(hs.hexdigest()==R12 and ht.hexdigest()==target_sha,'direct camera replay SHA')
    return [dict(name=path.name,records=len(changed),bytes=path.stat().st_size,sha256=sha(path),source=s,target=t) for path,s,t in [(fw,R12,target_sha),(rv,target_sha,R12)]]
def main():
    p=argparse.ArgumentParser(__doc__)
    for key in ('r11','r12','old-audit','out','elf','manifest'):p.add_argument('--'+key,type=Path,required=True)
    mode=p.add_mutually_exclusive_group(required=True);mode.add_argument('--plan',action='store_true');mode.add_argument('--build',action='store_true');mode.add_argument('--recover',action='store_true')
    a=p.parse_args()
    A=module(P.parent/'f25-r11-vendor-assembly5/assemble.py',R11_SOURCE,'old_assembly')
    module(P.parent/'f25-r12-vendor-assembly5/assemble_r12.py',R12_SOURCE,'c2_assembly')
    A.FROZEN_FS_WTIME=TIME
    base=A.local_file(a.r11);req(base.stat().st_size==SIZE and sha(base)==R11,'immutable R11 exact')
    oldpatch=records(A,a.old_audit/'r11-c2-to-r12.delta.bin',FORWARD)
    invpatch=records(A,a.old_audit/'r12-to-r11-c2.delta.bin',INVERSE)
    req(set(oldpatch)==set(invpatch),'retained old inverse set')
    check_virtual(base,oldpatch,R12)
    with base.open('rb') as f:
        for off,b in invpatch.items():f.seek(off);req(f.read(BLK)==b,'retained inverse restores R11 block')
    orig=a.r12.absolute();out=a.out.absolute();target=out/NEW_NAME;journal=out/'recovery-journal.json'
    req(orig.name==OLD_NAME and not orig.is_symlink() and not target.is_symlink(),'exact old/new raw names')
    if a.recover:
        req(journal.is_file() and not journal.is_symlink() and not orig.exists() and target.is_file(),'only interrupted named candidate')
        j=json.loads(journal.read_text());req(j['r11']==str(base) and j['r12_original']==str(orig) and j['candidate']==str(target) and j['r12_sha256']==R12,'recovery journal pin')
        reconstruct(A,base,oldpatch,target);os.rename(target,orig);sync_dir(orig.parent);sync_dir(out)
        j['phase']='ROLLED_BACK';durable_json(journal,j);return
    orig=A.local_file(orig);req(not base.samefile(orig),'distinct R11 and C2 source')
    for delta,s,t,hs,ht in [(a.old_audit/'r11-c2-to-r12.delta.bin',base,orig,R11,R12),(a.old_audit/'r12-to-r11-c2.delta.bin',orig,base,R12,R11)]:
        req(A.delta_replay(s,t,delta,hs,ht)['records']==248,'old direct full replay')
    old=old_inventory(A,orig)
    m,b=candidate(A,A.local_file(a.elf),A.local_file(a.manifest),orig,old)
    print('PREFLIGHT PASS original R12 exact recovery, full catalog, verified one existing camera DSO replacement candidate',flush=True)
    if a.plan:return
    req(MANIFEST_SHA and sha(a.manifest)==MANIFEST_SHA,'reviewed manifest not frozen; no image mutation')
    req(not out.exists() and not out.is_symlink() and orig.stat().st_dev==out.parent.stat().st_dev and shutil.disk_usage(out.parent).free>=96*1024*1024,'same allocation, new directory, 96MiB reserve')
    out.mkdir(mode=0o700);sync_dir(out.parent)
    j=dict(phase='PREPARED',r11=str(base),r11_sha256=R11,r12_original=str(orig),r12_sha256=R12,candidate=str(target),old_forward=str(a.old_audit/'r11-c2-to-r12.delta.bin'),old_forward_sha256=FORWARD,old_inverse=str(a.old_audit/'r12-to-r11-c2.delta.bin'),old_inverse_sha256=INVERSE,manifest_sha256=MANIFEST_SHA)
    durable_json(journal,j)
    os.rename(orig,target);sync_dir(orig.parent);sync_dir(out)
    try:
        j['phase']='MUTATING';durable_json(journal,j)
        A.install_existing(target,{PATH:b},old[3],old[6],old[2],old[4],old[5],out)
        protected=verify(A,target,old,b);target_sha=sha(target)
        deltas=compare_virtual(A,base,oldpatch,target,out,protected,target_sha)
        sets=[]
        for s,t,hs,ht,name in [(base,target,R11,target_sha,'r11-c2-to-r12-camera.delta.bin'),(target,base,target_sha,R11,'r12-camera-to-r11-c2.delta.bin')]:
            d=out/name;result,changed=A.delta_generate(s,t,d);req(result==A.delta_replay(s,t,d,hs,ht),'direct R11 replay')
            deltas.append(dict(name=name,**result));sets.append(changed)
        req(sets[0]==sets[1] and sha(base)==R11,'unchanged R11')
        check_virtual(base,oldpatch,R12)
        report=dict(status='R12_CAMERA_C2_DIAGNOSTIC_OFFLINE_ONLY',r11_sha256=R11,original_r12_sha256=R12,target_sha256=target_sha,target_bytes=SIZE,manifest=m,deltas=deltas)
        durable_json(out/'audit.json',report);j['phase']='COMPLETE';j['target_sha256']=target_sha;durable_json(journal,j)
        print(json.dumps(report,indent=2),flush=True)
    except BaseException:
        j['phase']='RECOVERING';durable_json(journal,j)
        reconstruct(A,base,oldpatch,target);req(not orig.exists(),'original path collision')
        os.rename(target,orig);sync_dir(orig.parent);sync_dir(out)
        j['phase']='ROLLED_BACK';durable_json(journal,j);raise
if __name__=='__main__':main()
