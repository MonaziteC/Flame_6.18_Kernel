#!/usr/bin/env python3
"""OFFLINE ONLY. Exact R7->temporary R9 diagnostic vendor, no mounts/device writes.
Preserves all 4 *original inode numbers* using debugfs allocation; writes payload bytes only
to reread allocated data blocks. Audits metadata and exact physical delta replay.
"""
import argparse, hashlib, json, os, re, shutil, struct, subprocess
from pathlib import Path

SIZE=941215744
BLK=4096
R7_SHA='be1d41f0f6f2a670fd80a9003e4611934d1d8ce1ed8ea72dd0ae9f6dc9669b53'
R8_SHA='22a7835cc9990e2847331b698c2ddf7f8ee7c6a85288d9fe32d178a12fceac24'
R8_DELTA_SHA='93b88e40d1b621006f9f42d0627ecb164b40b11a7faa717d878ba605fe756695'
R9_SHA='f87912ca40bccb2f6b686c189f8ae05501c944bbe681c9233b17946755e27fe9'
FINAL_DELTAS={
    R7_SHA:(630,2583000,'a9ff607830de9624badd0a53e3e568b83d691e5bca58a8d79b1b941e1262865d'),
    R8_SHA:(634,2599400,'6cc508aac0794d22e8e3fa44105d366d90b3a3857b16496c9d0f529a116ad1e5'),
}
# Reproduce the *actual* released ext4 superblock write time. This is offline
# filesystem build metadata, not a fabricated runtime/kernel/exposure timestamp.
FROZEN_FS_WTIME=1798732860
TARGET_NAME='vendor_Flame_R23-F25-Camera-SSC-R9-DIAGNOSTIC.img'
INPUT_NAMES=('r7','r8','r8_delta','hal','core','mapper','minigbm')
XML='/etc/media_codecs_c2.xml'
XML_R7='28ad29fa078bb370ad29764c2dbb74c4e4df0bfc7348333335e21f6a9e5b9b7d'
XML_R8='98224ece20e42f975ef7de55a6fff849cf6c20af3b7808240a5669d72b5c26db'
ROWS=[
 ('/lib64/hw/camera.msmnile.so','hal',
  '86aba4ede3ccce184eb601c09833f0f55f36484dd0a5507b0c9980648d814dca',
  'f2b6f7dca9b45b0bf0ac0b51882dd4c8854e10db364876f8a4b749e7d8a4766d',
  2144,1092976,940112,'vendor_file'),
 ('/lib64/libcamera.so','core',
  '9fa3e669fd09f37de5b86c233b31037492dbe513a552ee40abf0be3dcad7f7f4',
  '78a3875103361d03bf6ae0d3d89846a609d350c7d658703f17b2148ce14392b0',
  3285,1370080,1388312,'vendor_file'),
 ('/lib64/libflame_mapper5.so','mapper',
  '23f0acad3e8e9918dd0840947a10a5bbea0740418345b7342e805eda12c35c8a',
  '6564be5d84346feb7cb7b76638e34fb4969b98feb0645504810b430b68970659',
  3289,122248,69656,'vendor_file'),
 ('/lib64/libminigbm_gralloc.so','minigbm',
  '203fda7cf6f5f012623d237049ec340a740dc36a4718cf7f77070c1274f951ea',
  'a1f6bcccddb85e908cd0b3cbe47ff00713a15af0678810091e8a7a3671fe611b',
  2119,183816,142680,'same_process_hal_file'),
]
ALLOW={r[0] for r in ROWS}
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

def preflight_paths(q):
    # No guessed host paths, no symlink inputs, no overwrite (including broken links).
    inputs=[]
    for field in INPUT_NAMES:
        p=Path(getattr(q,field)).expanduser()
        req(p.is_file() and not p.is_symlink(),('input must be a local regular non-symlink file',field))
        p=p.resolve(strict=True);setattr(q,field,p);inputs.append(p)
    req(len(set(inputs))==len(inputs),'input paths must be distinct')
    req(all(not a.samefile(b) for i,a in enumerate(inputs) for b in inputs[i+1:]),'input aliases/hardlinks rejected')
    outputs=[]
    for field in ('dest','out'):
        p=Path(getattr(q,field)).expanduser()
        req(p.parent.is_dir() and not p.exists() and not p.is_symlink(),('output parent must exist and output must be new',field))
        p=p.parent.resolve(strict=True)/p.name
        req(p not in inputs and not p.exists() and not p.is_symlink(),('output/input alias or existing output',field))
        setattr(q,field,p);outputs.append(p)
    req(outputs[0]!=outputs[1] and q.dest.name==TARGET_NAME,'distinct new output paths; exact diagnostic target basename required')
    # The outputs are independently created via mkdir / exclusive-create, never overwrite.
    return q

def main():
    a=argparse.ArgumentParser(description=__doc__)
    for f in INPUT_NAMES+('dest','out'):
        a.add_argument('--'+f.replace('_','-'),dest=f,type=Path,required=True)
    q=preflight_paths(a.parse_args())
    for p,hash_ in [(q.r7,R7_SHA),(q.r8,R8_SHA)]:
        req(p.is_file() and p.stat().st_size==SIZE and sha(p)==hash_,('base hash',p))
    req(sha(q.r8_delta)==R8_DELTA_SHA,'R8 delta hash')
    r8_exact=delta_replay(q.r7,q.r8,q.r8_delta,R7_SHA,R8_SHA)
    print('Prior R7->R8 replay exact:',r8_exact,flush=True)
    req(h(cat(q.r7,XML))==XML_R7 and h(cat(q.r8,XML))==XML_R8,'codec base hashes')
    payload={};lock=[]
    for p,src,old,new,ino,olen,nlen,label in ROWS:
        source=getattr(q,src)
        req(source.is_file() and not source.is_symlink() and source.stat().st_size==nlen,('source type/len',p))
        b=source.read_bytes()
        req(h(b)==new and h(cat(q.r7,p))==old and h(cat(q.r8,p))==old,('payload or old hash',p))
        req(b[:4]==b'\x7fELF' and b[4:6]==b'\x02\x01' and struct.unpack_from('<H',b,18)[0]==183,('ARM64 ELF',p))
        payload[p]=b
        lock.append(dict(path=p,expected_old=old,sha256=new,inode=ino,original_bytes=olen,bytes=nlen,mode='0644',uid=0,gid=0,flags='0x80000',selinux='u:object_r:'+label+':s0'))
    dirs,ent=inventory(q.r7);paths=['/']+sorted(ent)
    oldstat=st(q.r7,paths);ea=eavalues(q.r7,oldstat)
    for p,src,old,new,ino,olen,nlen,label in ROWS:
        meta=stmeta(oldstat[p])
        req(meta[:9]==(str(ino),'regular','0644','0x80000','0','0','0',str(olen),'1'),(p,meta))
        req(attrs(oldstat[p])=={'security.selinux':str(len(label)+15)},p)
        req(ea[p+' security.selinux']==('u:object_r:'+label+':s0\0').encode(),('actual SELinux',p))
    allblockpaths=[p for p in paths if stmeta(oldstat[p])[1] in ('regular','directory')]
    oldmaps=mapping(q.r7,allblockpaths)
    unchanged=unmodified_blocks(oldstat,oldmaps,ALLOW)
    print('Base inventory',len(paths),'inodes-by-path',len(dirs),'dirs',len(ea),'EA values',flush=True)
    req(shutil.disk_usage(q.dest.parent).free>=SIZE+500*1024*1024,'destination filesystem headroom')
    req(shutil.disk_usage(q.out.parent).free>=16*1024*1024,'audit/delta filesystem headroom')
    print('Clone R7 into temporary diagnostic image',flush=True)
    q.out.mkdir(mode=0o700)
    with q.r7.open('rb') as f,q.dest.open('xb') as dst:
        os.fchmod(dst.fileno(),0o600)
        shutil.copyfileobj(f,dst,1024*1024)
        dst.flush();os.fsync(dst.fileno())
    req(sha(q.dest)==R7_SHA,'exact clone check')
    bmap={}
    cmds=[]
    for p,src,old,new,ino,olen,nlen,label in ROWS:
        nold=(olen+BLK-1)//BLK;nnew=(nlen+BLK-1)//BLK
        if nnew<nold:cmds.append(f'punch {p} {nnew} {nold-1}')
        cmds.extend(f'bmap -a {p} {j}' for j in range(nnew))
        cmds.append(f'set_inode_field {p} size {nlen}')
    wr=rows_from(run(q.dest,cmds,True),cmds)
    for cmd,row in wr.items():
        if cmd.startswith('bmap -a '):req(re.fullmatch(r'\d+\n?',row) is not None,('allocation result',cmd,row))
        else:req(row.strip()=='',('mutation result',cmd,row))
    # Verify actual persisted allocation, then only write data at proven mappings.
    pre=st(q.dest,paths)
    for p in paths:
        if p in ALLOW:check_invariants(oldstat[p],pre[p])
        else:req(oldstat[p]==pre[p],('unmodified stat after allocation',p))
    premaps=mapping(q.dest,allblockpaths)
    seen=set()
    for p,_,_,_,_,_,nlen,_ in ROWS:
        commands=[f'bmap {p} {j}' for j in range((nlen+BLK-1)//BLK)]
        result=rows_from(run(q.dest,commands),commands)
        out=[]
        for j,cmd in enumerate(commands):
            req(re.fullmatch(r'\d+\n?',result[cmd]) is not None,('reread map',cmd,result[cmd]))
            b=int(result[cmd])
            req(b==int(wr[f'bmap -a {p} {j}']) and 0<b<SIZE//BLK and b in premaps[p] and b not in seen and b not in unchanged,('unsafe payload block',p,j,b))
            out.append(b);seen.add(b)
        bmap[p]=out
    for p in allblockpaths:
        if p not in ALLOW:req(oldmaps[p]==premaps[p],('unmodified mapping changed',p))
    (q.out/'allocation-fsck.txt').write_text(fsck(q.dest))
    with q.dest.open('r+b',buffering=0) as f:
        for p,data in payload.items():
            for j,b in enumerate(bmap[p]):
                bytes_=data[j*BLK:(j+1)*BLK].ljust(BLK,b'\0')
                f.seek(b*BLK);req(f.write(bytes_)==BLK,('short write',p,b))
        os.fsync(f.fileno())
    (q.out/'final-fsck.txt').write_text(fsck(q.dest))
    # Scope audit: every path, *numeric* inode, every mode/owner/flag and raw EA value,
    # all unchanged inode stat (including timestamp/extent data) and all data mappings.
    nd,ne=inventory(q.dest)
    req(set(nd)==set(dirs) and set(ne)==set(ent),'directory/path set differs')
    for p,v in ent.items():
        if p in ALLOW:req(v[:4]==ne[p][:4],('target directory entry',p,v,ne[p]))
        else:req(v==ne[p],('other directory entry',p,v,ne[p]))
    finalstat=st(q.dest,paths);finmaps=mapping(q.dest,allblockpaths)
    req(eavalues(q.dest,finalstat)==ea,'all EA bytes')
    for p in paths:
        if p in ALLOW:check_invariants(oldstat[p],finalstat[p]);req(cat(q.dest,p)==payload[p],('installed data',p))
        else:req(oldstat[p]==finalstat[p],('unchanged stat',p))
    req(finmaps==premaps,'unexpected data map change during payload write')
    req(cat(q.dest,XML)==cat(q.r7,XML) and h(cat(q.dest,XML))==XML_R7,'exact R7 codec XML restored')
    finalsha=sha(q.dest)
    # Hard gate: the offline rebuild must be the exact previously audited
    # release bytes, not just some plausible ext4 image.
    req(finalsha==R9_SHA,('reproducibility mismatch; do not use candidate',finalsha,R9_SHA))
    rel=[]
    d7=q.out/'r7-to-r9.delta.bin';d8=q.out/'r8-to-r9.delta.bin'
    for base,basehash,d in [(q.r7,R7_SHA,d7),(q.r8,R8_SHA,d8)]:
        r,changed=delta_generate(base,q.dest,d)
        req(r==delta_replay(base,q.dest,d,basehash,finalsha),('delta verification failed',d))
        if basehash==R7_SHA:req(not changed&unchanged,'delta overlaps unchanged data/dir blocks')
        req((r['records'],r['bytes'],r['sha256'])==FINAL_DELTAS[basehash],('frozen release delta mismatch',d.name))
        rel.append(r)
        print(d.name,r,flush=True)
    req(sha(q.r7)==R7_SHA and sha(q.r8)==R8_SHA,'bases remain unchanged')
    # Lock output only after all gates pass. No label claiming production approval.
    summary=dict(status='DIAGNOSTIC_ONLY_OFFLINE_ASSEMBLY_VERIFIED_NOT_DEVICE_TESTED',
      target_sha256=finalsha,target_size=SIZE,offline_fs_wtime=FROZEN_FS_WTIME,latest_raw_capability='OFF',codec_xml_sha256=XML_R7,
      original_r7_sha256=R7_SHA,original_r8_sha256=R8_SHA,prior_r8_delta=r8_exact,
      inode_numbers_preserved=True,all_paths_checked=len(paths),directories_checked=len(dirs),
      metadata_stat_exact_except_allowed_length_alloc=True,ea_values_exact=len(ea),
      data_mapping_records=len(allblockpaths),unchanged_data_directory_blocks=len(unchanged),
      no_unchanged_data_blocks_overlapped=True,fsck_exit=0,explicit_changed_paths=len(lock),
      changes=lock,deltas=rel)
    (q.out/'payload-lock.json').write_text(json.dumps(lock,indent=2)+'\n')
    (q.out/'audit.json').write_text(json.dumps(summary,indent=2)+'\n')
    print(json.dumps(summary,indent=2),flush=True)
if __name__=='__main__':main()
