#!/usr/bin/env python3
"""Flame F25 R10 offline exact-vendor assembly (frozen, fail-closed).
Immutable R9 raw input. Replaces only reviewed existing regular inodes.
No mounting, flashing, system/persist modifications or device connection.
"""
import argparse, hashlib, json, os, re, shutil, stat, struct, subprocess
from pathlib import Path

SIZE=941215744
BLK=4096
R9_SHA='f87912ca40bccb2f6b686c189f8ae05501c944bbe681c9233b17946755e27fe9'
TARGET_NAME='vendor_Flame_R23-F25-Camera-SSC-R10-RECOVERY-DIAGNOSTIC.img'
# Final exact reviewed manifest and actual assembled/replayed artifact pins.
FROZEN_MANIFEST_SHA='beb528c1ae2e4abc3137e75dabbcb8309b1ae2adb120fc679a82f290b48d08a5'
FROZEN_R10_SHA='7eba7198b0a3dc5a881942973bba11bfc629b4951b2e2385728ede658720bcb4'
FROZEN_DELTAS={
    'r9-to-r10.delta.bin':(49,200900,'8a25e2ee4e43d9b98fcb184865e6c7e141b55568e605cb221317423b6e96bbd4'),
    'r10-to-r9.delta.bin':(49,200900,'83970d4c98c68d1fb93f6f0c91f162c938f3d95cd53ddcd4aa75abfac5f05b36'),
}
FROZEN_FS_WTIME=1798735888
# Exact R9 ext4 data/metadata locks, read-only verified. Final manifest
# must list exactly these twelve existing inodes.
# path: (old SHA, inode, length, mode, uid, gid, SELinux TYPE, payload kind)
PINNED={
 '/lib64/libash.so':('0c55f97b37423d6e64b0ce1b35f08df8cd815148016d0ca63395d77b5e6225f6',2202,33160,'0644',0,0,'vendor_file','elf'),
 '/lib64/sensors.ssc.so':('d81b863ea87e144e5c78ae95c6025fa99ae6a6319eba66b88281599e8e5a44d7',2599,656792,'0644',0,0,'vendor_file','elf'),
 '/bin/flame_sensor_seed':('d17310084ee432983e0aa1b2a2459dec0e212826d3ac9072e1ff91f2d06e4409',3278,20864,'0755',0,2000,'vendor_flame_sensor_seed_exec','elf'),
 '/etc/init/flame-sensor-seed.rc':('3d5acd2d23e9902a0f6b399f617dc4a8f01b983249ee27206927dba34ca00a96',3291,1780,'0644',0,0,'vendor_configs_file','rc'),
 '/bin/flame_sscrpcd':('992ddad87cf120d8c1d163536950f88537ab9badd89986d6573071805dfac184',3280,7440,'0755',0,2000,'sensors_exec','elf'),
 '/bin/flame_ssc_gate':('7f2d23d2aeb1fb492e4f503d112a9e04af1ddaadf70015090db718f026a38880',3279,19096,'0755',0,2000,'vendor_flame_ssc_gate_exec','elf'),
 '/etc/init/vendor.sensors.sscrpcd.rc':('5d642a6e2f725fd729272a1c6c8e7608dbdb390c855d41bf43df9261cf70f55a',712,2485,'0644',0,0,'vendor_configs_file','rc'),
 '/etc/init/init.flame618.rc':('13747e7d727fb0fe906a5c267a79ac920749e1336185147895e194bdea9d3b68',3257,1833,'0644',0,0,'vendor_configs_file','rc'),
 '/etc/init/android.hardware.sensors@2.0-service-multihal.rc':('4c15f1744574bca22dfac4071255941c853c546291e74d41dbf065078c14db18',649,280,'0644',0,0,'vendor_configs_file','rc'),
 '/etc/selinux/vendor_property_contexts':('87258629bc7c4619dd4b4e6f48a9aa376c690e721b7aadf01aa6642e384c9122',837,15923,'0644',0,0,'vendor_configs_file','append'),
 '/etc/selinux/vendor_file_contexts':('8c06b02a06ebf642943dbde2c474ffc448ffc88f27308c849a9a49b0cc14e7e0',674,73645,'0644',0,0,'vendor_configs_file','append'),
 '/etc/selinux/vendor_sepolicy.cil':('206c88d36f2bd478fc9afa0f7043e2132a9a34f74935fdbb69c31af4282e897f',828,863055,'0644',0,0,'vendor_configs_file','append'),
}
# If an agent requests changes beyond PINNED, stop and obtain explicit review.
# No arbitrary additions/removal/relabel, no generic patcher.
FINAL_ALLOW=frozenset(PINNED)
PROTECTED={
 '/lib64/hw/camera.msmnile.so':'f2b6f7dca9b45b0bf0ac0b51882dd4c8854e10db364876f8a4b749e7d8a4766d',
 '/lib64/libcamera.so':'78a3875103361d03bf6ae0d3d89846a609d350c7d658703f17b2148ce14392b0',
 '/lib64/libflame_mapper5.so':'6564be5d84346feb7cb7b76638e34fb4969b98feb0645504810b430b68970659',
 '/lib64/libminigbm_gralloc.so':'a1f6bcccddb85e908cd0b3cbe47ff00713a15af0678810091e8a7a3671fe611b',
 '/etc/media_codecs_c2.xml':'28ad29fa078bb370ad29764c2dbb74c4e4df0bfc7348333335e21f6a9e5b9b7d',
 '/lib64/libflame_chre_sdsp.so':'e08dcf7bae7e41f74cda44e74c82e13460092bb4c908b723bebc2bf0dbea89d9',
}
ASH_NEW='e734ef4b76fb78fec8bdd4d404f1068019062ec04ef25750fd530cfa3f2c6170'
def req(ok,msg):
    if not ok: raise RuntimeError(msg)
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def h(b):return hashlib.sha256(b).hexdigest()
def ext4_env(write=False):
    env=os.environ.copy()
    env['LC_ALL']='C';env['TZ']='UTC'
    if write:
        # e2fsprogs 1.47.2 supports this deterministic offline metadata time.
        req(FROZEN_FS_WTIME is not None,"offline write time not frozen")
        env['E2FSPROGS_FAKE_TIME']=str(FROZEN_FS_WTIME)
        env['SOURCE_DATE_EPOCH']=str(FROZEN_FS_WTIME)
    else:
        env.pop('E2FSPROGS_FAKE_TIME',None);env.pop('SOURCE_DATE_EPOCH',None)
    return env
def run(img,cmds,write=False):
    a=['debugfs']+(['-w'] if write else [])+['-f','/dev/stdin',str(img)]
    r=subprocess.run(a,input=('\n'.join(cmds)+'\n').encode(),capture_output=True,check=True,env=ext4_env(write))
    err=r.stderr.decode(errors='replace').strip()
    # Exact tool banner only. Debugfs sometimes returns 0 despite a failing command.
    req(re.fullmatch(r'debugfs 1\.47\.2 \([^\n]+\)',err) is not None,(cmds[:3],err[:1200]))
    return r.stdout.decode('utf-8')
def rows_from(out,cmds):
    parsed={}
    for s in out.split('debugfs: ')[1:]:
        k,v=s.split('\n',1)
        req(k not in parsed,('duplicate command output',k))
        parsed[k]=v
    req(set(parsed)==set(cmds),('command count/mismatch',len(parsed),len(cmds)))
    return parsed
def queries(img,verb,args):
    cmds=[verb+' '+p for p in args]
    if not cmds:return {}
    r=rows_from(run(img,cmds),cmds)
    return {p:r[verb+' '+p] for p in args}
def cat(img,path):
    r=subprocess.run(['debugfs','-R','cat '+path,str(img)],capture_output=True,check=True,env=ext4_env())
    req(re.fullmatch(rb'debugfs 1\.47\.2 \([^\n]+\)\n',r.stderr) is not None,('cat',path,r.stderr))
    return r.stdout

def inventory(img):
    # Read directory entries directly, recursively, with no rdump/large tree.
    pending=['/'];dirs={};entries={}
    while pending:
        cur=pending;pending=[]
        for p,s in queries(img,'ls -p',cur).items():
            req(p not in dirs,p);dirs[p]=s
            for line in s.strip().splitlines():
                fields=line.split('/')
                req(len(fields)==8 and fields[0]==fields[-1]=='',('ls -p format',line))
                _,ino,mode,uid,gid,name,size,_=fields
                if name in ('.','..') or ino=='0':continue
                req(not re.search(r'\s|["\\]',name) and name and name not in ('','.','..'),(p,name))
                path=p.rstrip('/')+'/'+name
                req(path not in entries,path)
                entries[path]=(ino,mode,uid,gid,size)
                if int(mode,8)&0o170000==0o040000: pending.append(path)
    return dirs,entries

def st(img,paths):return queries(img,'stat',paths)
def stmeta(s):
    a=re.search(r'Inode:\s*(\d+)\s+Type:\s*(.*?)\s+Mode:\s*([0-7]+)\s+Flags:\s*(0x[0-9a-fA-F]+)',s)
    b=re.search(r'User:\s*(\d+)\s+Group:\s*(\d+)\s+Project:\s*(\d+)\s+Size:\s*(\d+)',s)
    c=re.search(r'Links:\s*(\d+)\s+Blockcount:\s*(\d+)',s)
    req(a and b and c,('metadata parse',s[:200]))
    return a.groups()+b.groups()+c.groups()
def attrs(s):
    vals=re.findall(r'^\s+([\w.]+) \((\d+)\)',s,re.M)
    req(len({k for k,_ in vals})==len(vals),('duplicate EA',s[:100]))
    return dict(vals)
def eavalues(img,stats):
    lens={p+' '+k:int(n) for p,s in stats.items() for k,n in attrs(s).items()}
    out={}
    for a,s in queries(img,'ea_get -x',lens).items():
        key=a.rsplit(' ',1)[1]
        m=re.fullmatch(re.escape(key)+r' \((\d+)\) = ?((?:[\da-fA-F]{2}\s*)*)',s.strip())
        req(m is not None,('EA byte parse',a))
        b=bytes.fromhex(m[2])
        req(len(b)==int(m[1])==lens[a],('EA len',a))
        out[a]=b
    return out
def mapping(img,paths):
    return {p:tuple(map(int,s.split())) for p,s in queries(img,'blocks',paths).items()}
def fsck(img):
    # -f -n is a full read-only check; no -y/repair.
    p=subprocess.run(['e2fsck','-f','-n',str(img)],capture_output=True,text=True,env=ext4_env())
    req(p.returncode==0,('e2fsck',p.returncode,p.stdout,p.stderr))
    return p.stdout+p.stderr
def check_invariants(old,new):
    a,b=stmeta(old),stmeta(new)
    req(a[:7]==b[:7] and a[8]==b[8],('inode/type/mode/flags/uid/gid/proj/link count changed',a,b))
    # Drop only fields expected to change with length/allocation + inode checksum.
    def sans(s):
        s=s.split('EXTENTS:',1)[0]
        s=re.sub(r'(?<=Size:)\s*\d+',' <size>',s)
        s=re.sub(r'(?<=Blockcount:)\s*\d+',' <blockcount>',s)
        s=re.sub(r'^Inode checksum:.*\n','',s,flags=re.M)
        return s
    req(sans(old)==sans(new),('non-size inode field changed',sans(old),sans(new)))
def unmodified_blocks(stats,blockmap,allowed):
    return {b for p,m in blockmap.items() if p not in allowed for b in m}
def delta_generate(base,target,dest):
    req(not dest.exists(),dest)
    sh=hashlib.sha256();th=hashlib.sha256();n=0;changed=set()
    with base.open('rb') as f,target.open('rb') as t,dest.open('xb') as d:
        for off in range(0,SIZE,BLK):
            a,b=f.read(BLK),t.read(BLK)
            req(len(a)==len(b)==BLK,off)
            sh.update(a);th.update(b)
            if a!=b:
                d.write(struct.pack('<I',off)+b);n+=1;changed.add(off//BLK)
        req(not f.read(1) and not t.read(1),'raw trailing bytes')
    return dict(records=n,bytes=dest.stat().st_size,sha256=sha(dest),source=sh.hexdigest(),target=th.hexdigest()),changed
def delta_replay(base,target,delta,base_sha,target_sha):
    # Independent streaming byte equality of reconstructed blocks AND exact record set.
    db=delta.stat().st_size;req(db%4100==0,('delta length',db))
    sh=hashlib.sha256();th=hashlib.sha256();dh=hashlib.sha256();last=-1;n=0
    with base.open('rb') as f,target.open('rb') as t,delta.open('rb') as d:
        def nxt():
            v=d.read(BLK+4)
            req(not v or len(v)==BLK+4,'partial delta record')
            if not v:return None
            dh.update(v)
            o=struct.unpack_from('<I',v)[0]
            req(o%BLK==0 and o+BLK<=SIZE and o>last,('delta ordering/range',o,last))
            return o,v[4:]
        rd=nxt()
        for off in range(0,SIZE,BLK):
            a,b=f.read(BLK),t.read(BLK)
            req(len(a)==len(b)==BLK,off)
            sh.update(a)
            if rd is not None and rd[0]==off:
                req(a!=b and rd[1]==b,('unexpected delta block',off))
                a=rd[1];last=off;n+=1;rd=nxt()
            req(a==b,('replay differs',off))
            th.update(a)
        req(rd is None and not d.read(1) and not f.read(1) and not t.read(1),'trailing input')
    req(sh.hexdigest()==base_sha and th.hexdigest()==target_sha and n*4100==db,'delta digests/count')
    return dict(records=n,bytes=db,sha256=dh.hexdigest(),source=sh.hexdigest(),target=th.hexdigest())


def no_duplicate_object(pairs):
    d={}
    for k,v in pairs:
        req(k not in d,('duplicate JSON key',k));d[k]=v
    return d

def local_file(path):
    p=Path(path)
    req(p.is_file() and not p.is_symlink(),('expected regular local input',p.name))
    return p.resolve(strict=True)

def new_path(p):
    p=Path(p)
    req(p.parent.is_dir() and not p.exists() and not p.is_symlink(),('expected new output',p.name))
    parent=p.parent.resolve(strict=True)
    req(not (parent/p.name).exists() and not (parent/p.name).is_symlink(),'existing resolved output')
    return parent/p.name

def parse_manifest(path,inputs,base,require_frozen=False):
    p=local_file(path); raw=p.read_bytes(); digest=h(raw)
    m=json.loads(raw,object_pairs_hook=no_duplicate_object)
    req(set(m)=={'schema','r9_sha256','offline_fs_wtime','payloads'},'manifest exact fields')
    req(m['schema']=='flame-f25-r10-existing-inodes-v1' and m['r9_sha256']==R9_SHA,'manifest base/schema')
    tm=m['offline_fs_wtime'];req(type(tm) is int and 1600000000<=tm<=2147483647,'offline deterministic metadata time')
    req(isinstance(m['payloads'],list) and m['payloads'],'empty payload list')
    if require_frozen:
        req(FROZEN_MANIFEST_SHA is not None and digest==FROZEN_MANIFEST_SHA,'final manifest is not frozen/reviewed')
        req(FINAL_ALLOW is not None and tm==FROZEN_FS_WTIME,'final allowlist/write-time is not frozen')
    if FROZEN_MANIFEST_SHA is not None:req(digest==FROZEN_MANIFEST_SHA,'manifest mismatch')
    root=Path(inputs).resolve(strict=True);req(root.is_dir(),'payload input directory')
    out={};source_paths=[];locks=[]
    for row in m['payloads']:
        req(set(row)=={'path','input','bytes','sha256'},('payload exact fields',row))
        target,name=row['path'],row['input']
        req(target in PINNED and target not in out,('out-of-scope or duplicate path',target))
        req(re.fullmatch(r'[A-Za-z0-9_.@+\-]{1,120}',name) and name not in ('.','..'),('flat explicit local input',name))
        req(re.fullmatch(r'[a-f0-9]{64}',row['sha256']) and type(row['bytes']) is int and 0<row['bytes']<=8*1024*1024,'invalid payload lock')
        src=local_file(root/name);req(src.parent==root,'payload escaped directory')
        req(not src.samefile(base) and not src.samefile(p) and all(not src.samefile(s) for s in source_paths),'input alias/hardlink rejected')
        source_paths.append(src)
        b=src.read_bytes(); req(len(b)==row['bytes'] and h(b)==row['sha256'],('reviewed payload hash/length mismatch',target))
        oldhash,ino,oldlen,mode,uid,gid,label,kind=PINNED[target]
        old=cat(base,target);req(len(old)==oldlen and h(old)==oldhash,('R9 old payload mismatch',target))
        req(b!=old,('unchanged redundant payload',target))
        if kind=='elf':
            req(b[:6]==b'\x7fELF\x02\x01' and struct.unpack_from('<H',b,18)[0]==183,('ARM64 ELF',target))
            req(struct.unpack_from('<H',b,16)[0] in (2,3),('ELF type',target))
        else:
            req(b'\0' not in b,'text candidate contains NUL')
            b.decode('utf-8')
            req(b.endswith(b'\n'),'text candidate missing terminating newline')
        if kind=='append':
            req(b.startswith(old) and len(b)>len(old),'policy/contexts must append reviewed fragments only')
        if target=='/lib64/libash.so':req(h(b)==ASH_NEW and len(b)==oldlen,'wrong approved ASH candidate')
        out[target]=b
        locks.append(dict(path=target,source_name=name,expected_old=oldhash,sha256=h(b),inode=ino,
                          original_bytes=oldlen,bytes=len(b),mode=mode,uid=uid,gid=gid,
                          flags='0x80000',selinux='u:object_r:'+label+':s0'))
    actual=set(out)
    if FINAL_ALLOW is not None:req(actual==set(FINAL_ALLOW),'exact final payload set mismatch')
    req('/lib64/libash.so' in actual,'R10 joint must include exact ASH candidate')
    return digest,tm,dict(sorted(out.items())),sorted(locks,key=lambda r:r['path'])


def audit_base(base,full=True,targets=None):
    req(base.stat().st_size==SIZE and sha(base)==R9_SHA,'immutable exact R9 base mismatch')
    if targets is None:targets=set(PINNED)
    req(set(targets)<=set(PINNED),'unexpected audit target')
    for p,s in PROTECTED.items():req(h(cat(base,p))==s,('protected R9 payload differs',p))
    if full:
        dirs,ent=inventory(base);paths=['/']+sorted(ent)
        oldstats=st(base,paths);ea=eavalues(base,oldstats)
        allmap=[p for p in paths if stmeta(oldstats[p])[1] in ('regular','directory')]
        oldmaps=mapping(base,allmap)
    else:
        paths=sorted(targets);oldstats=st(base,paths);ea=eavalues(base,oldstats)
        dirs=ent=allmap=oldmaps=None
    for p in sorted(targets):
        oldhash,ino,length,mode,uid,gid,label,kind=PINNED[p]
        meta=stmeta(oldstats[p])
        req(meta[:9]==(str(ino),'regular',mode,'0x80000',str(uid),str(gid),'0',str(length),'1'),('R9 inode pin',p,meta))
        labelbytes=('u:object_r:'+label+':s0\0').encode()
        req(attrs(oldstats[p])=={'security.selinux':str(len(labelbytes))},('unexpected xattrs',p))
        req(ea[p+' security.selinux']==labelbytes,('R9 SELinux label',p))
        old=cat(base,p);req(len(old)==length and h(old)==oldhash,('R9 exact old file',p))
        print('R9 pinned',p,'inode',ino,'size',length,'mode',mode,'uid/gid',uid,gid,'label',label,flush=True)
    if full:print('Full read-only inventory',len(paths),'paths',len(dirs),'directories',len(ea),'raw EA values',len(allmap),'mapping records',flush=True)
    return dirs,ent,paths,oldstats,ea,allmap,oldmaps


def count_nonzero(base):
    zero=bytes(BLK);n=0;count=0;digest=hashlib.sha256()
    with base.open('rb') as f:
        while b:=f.read(BLK):
            req(len(b)==BLK,'partial block in raw')
            digest.update(b);count+=1;n+=b!=zero
    req(count*BLK==SIZE and digest.hexdigest()==R9_SHA,'base scan SHA')
    return n


def clone_sparse(base,dest,size=SIZE,expected=R9_SHA):
    # Sparse only where actual raw bytes are all zero. Ext4 metadata/data
    # allocated in source is not guessed from free-space bitmaps, preserving
    # even old nonzero freed-block bytes and exact input hash.
    zero=bytes(BLK);off=0;nonzero=0;digest=hashlib.sha256()
    with base.open('rb') as f,dest.open('xb') as dst:
        os.fchmod(dst.fileno(),0o600)
        while buf:=f.read(1024*1024):
            req(len(buf)%BLK==0,'partial sparse clone block')
            digest.update(buf)
            start=None
            for j in range(0,len(buf),BLK):
                if buf[j:j+BLK]!=zero:
                    nonzero+=1
                    if start is None:start=j
                elif start is not None:
                    dst.seek(off+start);req(dst.write(buf[start:j])==j-start,'short sparse write');start=None
            if start is not None:
                dst.seek(off+start);req(dst.write(buf[start:])==len(buf)-start,'short sparse tail write')
            off+=len(buf)
        req(off==size and digest.hexdigest()==expected,'base read during clone SHA')
        dst.truncate(size);dst.flush();os.fsync(dst.fileno())
    req(dest.stat().st_size==size and sha(dest)==expected,'exact sparse clone verification')
    return nonzero


def install_existing(dest,payload,oldstats,oldmaps,paths,ea,allmap,out):
    # All old inode numbers, metadata, ACLs and xattrs are preserved. Use
    # proven debugfs metadata allocation then direct write only to verified
    # persisted data block mapping, never truncating/recreating an inode.
    allow=set(payload);commands=[]
    logicals={}
    for p,b in payload.items():
        olen=int(stmeta(oldstats[p])[7]);nlen=len(b)
        nold=(olen+BLK-1)//BLK;nnew=(nlen+BLK-1)//BLK
        if nnew<nold:commands.append(f'punch {p} {nnew} {nold-1}')
        commands.extend(f'bmap -a {p} {j}' for j in range(nnew))
        if nlen!=olen:commands.append(f'set_inode_field {p} size {nlen}')
        logicals[p]=nnew
    req(commands,'no allocation commands')
    wr=rows_from(run(dest,commands,True),commands)
    for cmd,row in wr.items():
        if cmd.startswith('bmap -a '):req(re.fullmatch(r'\d+\n?',row) is not None,('allocation result',cmd,row))
        else:req(row.strip()=='',('mutation result',cmd,row))
    pre=st(dest,paths);premaps=mapping(dest,allmap)
    for p in paths:
        if p in allow:check_invariants(oldstats[p],pre[p])
        else:req(oldstats[p]==pre[p],('unchanged stat after allocation',p))
    req(eavalues(dest,pre)==ea,'raw xattrs changed during allocation')
    unchanged=unmodified_blocks(oldstats,oldmaps,allow);seen=set();bmap={}
    for p,n in logicals.items():
        cmds=[f'bmap {p} {j}' for j in range(n)]
        r=rows_from(run(dest,cmds),cmds);bmap[p]=[]
        for j,cmd in enumerate(cmds):
            req(re.fullmatch(r'\d+\n?',r[cmd]) is not None,('reread map',cmd))
            phys=int(r[cmd]);req(phys==int(wr[f'bmap -a {p} {j}']) and 0<phys<SIZE//BLK and phys in premaps[p] and phys not in seen and phys not in unchanged,('unsafe physical block',p,j,phys))
            bmap[p].append(phys);seen.add(phys)
    for p in allmap:
        if p not in allow:req(oldmaps[p]==premaps[p],('unchanged map',p))
    (out/'allocation-fsck.txt').write_text(fsck(dest))
    with dest.open('r+b',buffering=0) as f:
        for p,b in payload.items():
            for j,phys in enumerate(bmap[p]):
                data=b[j*BLK:(j+1)*BLK].ljust(BLK,b'\0')
                f.seek(phys*BLK);req(f.write(data)==BLK,('short payload write',p,phys))
        os.fsync(f.fileno())
    (out/'final-fsck.txt').write_text(fsck(dest))
    return premaps,unchanged


def verify_existing(base,target,out,payload,dirs,ent,paths,oldstats,ea,allmap,oldmaps):
    # Entirely read-only check of the actual frozen raw/deltas. No duplicate
    # full-size clone, no writes to the existing audit directory.
    req(target.stat().st_size==SIZE and sha(target)==FROZEN_R10_SHA,'frozen R10 target SHA/length')
    allow=set(payload);nd,ne=inventory(target)
    req(set(nd)==set(dirs) and set(ne)==set(ent),'directory/path set changed')
    for p,v in ent.items():
        if p in allow:req(v[:4]==ne[p][:4],('target entry changed',p))
        else:req(v==ne[p],('unchanged entry',p))
    finalstat=st(target,paths);finmaps=mapping(target,allmap)
    req(eavalues(target,finalstat)==ea,'all raw EA byte values')
    for p in paths:
        if p in allow:
            check_invariants(oldstats[p],finalstat[p]);req(cat(target,p)==payload[p],('payload bytes',p))
        else:
            req(oldstats[p]==finalstat[p],('unchanged stat',p))
            if p in oldmaps:req(oldmaps[p]==finmaps[p],('unchanged data maps',p))
    for p,s in PROTECTED.items():req(h(cat(target,p))==s,('protected payload',p))
    unchanged=unmodified_blocks(oldstats,oldmaps,allow)
    for src,dst,hs,ht,n in [(base,target,R9_SHA,FROZEN_R10_SHA,'r9-to-r10.delta.bin'),(target,base,FROZEN_R10_SHA,R9_SHA,'r10-to-r9.delta.bin')]:
        d=local_file(out/n);r=delta_replay(src,dst,d,hs,ht)
        req((r['records'],r['bytes'],r['sha256'])==FROZEN_DELTAS[n],'exact frozen delta lock')
        with d.open('rb') as f:
            while row:=f.read(BLK+4):
                req(struct.unpack_from('<I',row)[0]//BLK not in unchanged,'delta overlaps original unchanged block')
        print(n,r,flush=True)
    fsck(target);req(sha(base)==R9_SHA,'R9 not preserved')
    print('PASS read-only actual frozen R10, all 12 payloads, exact full inventory, EA, maps, fsck and bidirectional replay',flush=True)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--base',required=True,type=Path)
    modes=p.add_mutually_exclusive_group(required=True)
    modes.add_argument('--audit-base',action='store_true')
    modes.add_argument('--plan',action='store_true')
    modes.add_argument('--build',action='store_true')
    modes.add_argument('--verify-existing',action='store_true')
    p.add_argument('--manifest',type=Path);p.add_argument('--inputs',type=Path)
    p.add_argument('--dest',type=Path);p.add_argument('--out',type=Path)
    p.add_argument('--reserve-mib',type=int,default=96)
    a=p.parse_args();base=local_file(a.base)
    if a.audit_base:
        req(a.manifest is None and a.inputs is None and a.dest is None and a.out is None,'base-only audit has no output/input payload arguments')
        audit_base(base);print('R9 read-only fsck PASS',flush=True);fsck(base)
        print('Actual nonzero blocks',count_nonzero(base),'; no clone created',flush=True);return
    req(a.manifest is not None and a.inputs is not None,'explicit manifest and input directory required')
    if a.plan:req(a.dest is None and a.out is None,'plan creates no raw or audit output')
    elif a.build:req(a.dest is not None and a.out is not None and a.reserve_mib>=64,'build requires new outputs and >=64MiB headroom')
    else:req(a.dest is not None and a.out is not None,'read-only verify needs existing target and audit directory')
    # Validate full base before reading old payload data; no mutations here.
    req(base.stat().st_size==SIZE and sha(base)==R9_SHA,'immutable exact R9 base mismatch')
    mhash,tm,payload,locks=parse_manifest(a.manifest,a.inputs,base,require_frozen=a.build or a.verify_existing)
    dirs,ent,paths,oldstats,ea,allmap,oldmaps=audit_base(base,targets=set(payload))
    fsck(base);blocks=count_nonzero(base)
    print('Manifest SHA',mhash,'payload paths',len(payload),'exact raw nonzero blocks',blocks,flush=True)
    if a.plan:print(json.dumps(locks,indent=2));print('PLAN ONLY; no clone/output',flush=True);return
    if a.verify_existing:
        target=local_file(a.dest);out=a.out.resolve(strict=True)
        req(not target.samefile(base) and out.is_dir() and not a.out.is_symlink(),'read-only existing target/audit')
        verify_existing(base,target,out,payload,dirs,ent,paths,oldstats,ea,allmap,oldmaps);return
    req(FROZEN_FS_WTIME==tm,'offline metadata time')
    dest,out=new_path(a.dest),new_path(a.out)
    req(dest.name==TARGET_NAME and dest!=out and dest!=base and out!=base,'distinct exact target name')
    req(dest.parent!=out,'output parent cannot be the not-yet-created audit directory')
    reserve=a.reserve_mib*1024*1024
    payload_sum=sum(map(len,payload.values()))
    req(shutil.disk_usage(dest.parent).free>=blocks*BLK+reserve+payload_sum,'clone filesystem capacity is insufficient')
    req(shutil.disk_usage(out.parent).free>=16*1024*1024,'audit/delta headroom insufficient')
    print('Exclusive one sparse clone; actual base remains read-only',flush=True)
    out.mkdir(mode=0o700)
    req(clone_sparse(base,dest)==blocks,'sparse clone count mismatch')
    req(shutil.disk_usage(dest.parent).free>=reserve//2,'unexpected loss of clone headroom')
    premaps,unchanged=install_existing(dest,payload,oldstats,oldmaps,paths,ea,allmap,out)
    allow=set(payload)
    nd,ne=inventory(dest);req(set(nd)==set(dirs) and set(ne)==set(ent),'directory/path set changed')
    for p,v in ent.items():
        if p in allow:req(v[:4]==ne[p][:4],('target directory entry changed',p))
        else:req(v==ne[p],('other directory entry changed',p))
    finalstat=st(dest,paths);finmaps=mapping(dest,allmap)
    req(eavalues(dest,finalstat)==ea,'full raw xattr bytes changed')
    for p in paths:
        if p in allow:
            check_invariants(oldstats[p],finalstat[p]);req(cat(dest,p)==payload[p],('installed payload',p))
        else:req(oldstats[p]==finalstat[p],('unchanged final stat',p))
    req(finmaps==premaps,'mapping changed during direct payload writes')
    for p,s in PROTECTED.items():req(h(cat(dest,p))==s,('protected payload changed',p))
    finalsha=sha(dest)
    if FROZEN_R10_SHA is not None:req(finalsha==FROZEN_R10_SHA,'reproducibility failure')
    records=[]
    for base_,target_,basehash,targethash,n in [(base,dest,R9_SHA,finalsha,'r9-to-r10.delta.bin'),(dest,base,finalsha,R9_SHA,'r10-to-r9.delta.bin')]:
        d=out/n;r,ch=delta_generate(base_,target_,d)
        req(r==delta_replay(base_,target_,d,basehash,targethash),'delta streaming replay')
        req(not ch&unchanged,'delta overlaps unchanged directory/file data block')
        req((r['records'],r['bytes'],r['sha256'])==FROZEN_DELTAS[n],('frozen release delta mismatch',n))
        records.append(dict(name=n,**r));print(n,r,flush=True)
    req(sha(base)==R9_SHA,'immutable R9 source changed')
    summary=dict(status='R10_JOINT_DIAGNOSTIC_OFFLINE_ASSEMBLY_VERIFIED_NOT_DEVICE_TESTED',
       base_sha256=R9_SHA,target_sha256=finalsha,target_size=SIZE,manifest_sha256=mhash,
       offline_fs_wtime=tm,all_paths_checked=len(paths),directories_checked=len(dirs),ea_values_exact=len(ea),
       data_mapping_records=len(allmap),unchanged_file_dir_blocks=len(unchanged),explicit_changed_paths=len(locks),
       changes=locks,deltas=records,fsck_exit=0,protected_payloads=PROTECTED,all_inode_numbers_preserved=True)
    (out/'payload-lock.json').write_text(json.dumps(locks,indent=2)+'\n')
    (out/'audit.json').write_text(json.dumps(summary,indent=2)+'\n')
    print(json.dumps(summary,indent=2),flush=True)


if __name__=='__main__':main()
