#!/usr/bin/env python3
"""R15 no-CIL private delta writer. Uses anonymous memory only for raw ext4, never a mounted image/device."""
import hashlib,importlib.util,json,os,re,stat,struct,sys,zipfile
from pathlib import Path
from xml.etree import ElementTree as ET
import argparse
HEX=re.compile(r'^[a-f0-9]{64}$')
B=4096
p=argparse.ArgumentParser(description=__doc__)
p.add_argument('--reviewed-lock',type=Path,required=True)
p.add_argument('--reviewed-lock-sha256',required=True)
p.add_argument('--audit-source',type=Path,required=True,help='reviewed existing ext4 audit helper source')
p.add_argument('--e2fsprogs-root',type=Path,help='optional isolated approved e2fsprogs 1.47.2 tool root')
p.add_argument('--output',type=Path,required=True,help='fresh private output directory')
a=p.parse_args()
def require(x,m):
 if not x:raise ValueError(m)
def file_sha(x):
 require(x.is_file() and not x.is_symlink(),'regular local file required: '+x.name)
 with x.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def locked(x,digest):require(HEX.fullmatch(digest) and file_sha(x)==digest,'reviewed input hash mismatch: '+x.name)
locked(a.reviewed_lock,a.reviewed_lock_sha256);L=json.loads(a.reviewed_lock.read_bytes())
required={'schema','base','base_sha256','base_bytes','target_sha256','forward_sha256','inverse_sha256','records','free_before','free_after','camera','old_camera_sha256','new_camera_sha256','new_camera_bytes','old_media_xml_sha256','files','protected','audit_tool_sha256','offline_fs_wtime'}
require(set(L)==required and L['schema']=='r15-vendor-no-cil-private-v1','exact private lock schema')
N=L['base_bytes'];BASE=L['base_sha256'];OLD_CAMERA=L['old_camera_sha256'];NEW_CAMERA=L['new_camera_sha256'];OLD_XML=L['old_media_xml_sha256']
require(N==941215744 and type(L['records']) is int and L['records']>0 and all(HEX.fullmatch(L[k]) for k in required if k.endswith('sha256')),'invalid reviewed image/delta pins')
require(type(L['offline_fs_wtime']) is int and 1600000000<=L['offline_fs_wtime']<=2147483647,'offline deterministic write time')
if a.e2fsprogs_root:
 tool=a.e2fsprogs_root;os.environ['PATH']=str(tool/'usr/sbin')+':'+os.environ['PATH'];os.environ['LD_LIBRARY_PATH']=str(tool/'usr/lib/x86_64-linux-gnu')
locked(a.audit_source,L['audit_tool_sha256']);spec=importlib.util.spec_from_file_location('reviewed_ext4_audit',a.audit_source);A=importlib.util.module_from_spec(spec);spec.loader.exec_module(A);A.FROZEN_FS_WTIME=L['offline_fs_wtime']
need=A.req;h=A.h;dst=a.output
need(not dst.exists() and dst.parent.is_dir(),'fresh private output directory required');dst.mkdir(mode=0o700)
# Either an exact authorized raw base or a privately pinned historical source
# chain; never fetch or publish the original proprietary vendor bytes.
base=L['base'];over={}
if base.get('kind')=='raw':
 need(set(base)=={'kind','path'},'raw base schema');basepath=Path(base['path']);locked(basepath,BASE);need(basepath.stat().st_size==N,'raw base size')
elif base.get('kind')=='zip-delta-chain':
 need(set(base)=={'kind','zip','zip_sha256','member','deltas'},'historical base schema');basepath=Path(base['zip']);locked(basepath,base['zip_sha256'])
 for row in base['deltas']:
  need(set(row)=={'zip','zip_sha256','member','sha256'},'historical delta schema');z=Path(row['zip']);locked(z,row['zip_sha256'])
  with zipfile.ZipFile(z) as f:
   data=f.read(row['member']);need(h(data)==row['sha256'] and len(data)%4100==0,'malformed/pin historical delta');last=-1
   for i in range(0,len(data),4100):
    off=struct.unpack_from('<I',data,i)[0];need(last<off<N and off%B==0,'historical offset');over[off]=data[i+4:i+4100];last=off
else:raise ValueError('unknown base kind')
def chunks(f):
 off=0
 while (buf:=f.read(B*256)):
  need(len(buf)%B==0,'unexpected base ext4 block');bo=bytearray(buf)
  for i in range(0,len(bo),B):
   if off+i in over:bo[i:i+B]=over[off+i]
  yield off,bytes(bo);off+=len(bo)
 need(off==N,'base raw size')
def source_chunks():
 if base['kind']=='raw':
  with basepath.open('rb') as f:yield from chunks(f)
 else:
  with zipfile.ZipFile(basepath) as z,z.open(base['member']) as f:yield from chunks(f)

def fd_path(fd):return Path(f'/proc/{os.getpid()}/fd/{fd}')
def tempdata(data):
 fd=os.memfd_create('r15-private-payload');need(os.write(fd,data)==len(data),'temporary data');os.lseek(fd,0,0);return fd

def meta(s):return A.stmeta(s)
def free(fd):
 sb=os.pread(fd,1024,1024);need(struct.unpack_from('<H',sb,56)[0]==0xef53,'ext4 superblock');return {'blocks':struct.unpack_from('<I',sb,12)[0],'inodes':struct.unpack_from('<I',sb,16)[0]}

def sha_file(p):return A.sha(p)

def main():
 rows={'files':L['files'],'camera':L['camera']}
 expected={'/bin/hw/android.hardware.media.c2-default-service':'mediacodec_exec','/etc/init/flame-public-c2.rc':'vendor_configs_file','/etc/vintf/manifest/flame-public-c2.xml':'vendor_configs_file','/etc/media_codecs_flame_venus.xml':'vendor_configs_file','/etc/seccomp_policy/flame-venus-c2-arm64.policy':'vendor_configs_file','/etc/seccomp_policy/flame-venus-c2-arm64-ext.policy':'vendor_configs_file'}
 need(set(rows['files'])==set(expected),'exact six new files required');pay={};
 for p,row in rows['files'].items():
  f=Path(row['input']);need(f.is_file() and not f.is_symlink() and f.stat().st_size==row['bytes'] and sha_file(f)==row['sha256'],'new payload input '+p);pay[p]=f.read_bytes()
 camera=Path(rows['camera']);need(camera.is_file() and sha_file(camera)==NEW_CAMERA and camera.stat().st_size==L['new_camera_bytes'],'camera exact peer result')
 srv=pay['/bin/hw/android.hardware.media.c2-default-service'];need(srv[:6]==b'\x7fELF\x02\x01' and struct.unpack_from('<HH',srv,16)==(3,183),'expected ARM64 Android PIE')
 rc=pay['/etc/init/flame-public-c2.rc'].decode();need(rc.count('\nservice ')==1 and 'class hal' in rc and 'user mediacodec' in rc and 'flame_venus' in rc and 'group mediadrm camera drmrpc system' in rc and not re.search(r'(?im)^\s*(?:exec|modprobe|insmod|start|restart)\s',rc),'passive class-hal only init RC')
 need('vendor.flame.venus.public.enable 0' in rc and 'vendor.flame.venus.public.decision pending' in rc,'passive opt-in defaults')
 vx=ET.fromstring(pay['/etc/vintf/manifest/flame-public-c2.xml']);need(vx.findtext('hal/name')=='android.hardware.media.c2' and vx.findtext('hal/fqname')=='@1.0::IComponentStore/flame_venus','VINTF unique store')
 mx=ET.fromstring(pay['/etc/media_codecs_flame_venus.xml']);cs=mx.findall('Decoders/MediaCodec');need(len(cs)==1 and cs[0].attrib=={'name':'c2.flame.venus.avc.decoder','type':'video/avc','rank':'65536'},'exact low-rank narrow decoder')
 fd=os.memfd_create('r15-private-vendor');img=fd_path(fd);files=[]
 try:
  os.ftruncate(fd,N);hh=hashlib.sha256()
  for off,raw in source_chunks():
   hh.update(raw);need(os.pwrite(fd,raw,off)==len(raw),'R13 memory reconstruction')
  need(hh.hexdigest()==BASE and sha_file(img)==BASE,'exact historical R13 vendor SHA');oldfree=free(fd);need(oldfree==L['free_before'],'exact R13 capacity')
  A.fsck(img);dirs,entries=A.inventory(img);paths=['/']+sorted(entries);oldstats=A.st(img,paths);old_ea=A.eavalues(img,oldstats);allmap=[p for p in paths if meta(oldstats[p])[1] in ('regular','directory')];oldmaps=A.mapping(img,allmap)
  need(all(p not in entries for p in expected) and all(str(Path(p).parent) in dirs for p in expected),'new paths collision/parent absence')
  fc=A.cat(img,'/etc/selinux/vendor_file_contexts').decode();pc=A.cat(img,'/etc/selinux/vendor_property_contexts').decode()
  need(any('android\\.hardware\\.media\\.c2-default-service' in l and 'u:object_r:mediacodec_exec:s0' in l for l in fc.splitlines()),'already existing mediacodec exec context absent')
  need(not any(l.startswith('vendor.flame.venus.') or l.split()[:1]==['vendor.flame.'] for l in pc.splitlines()),'unexpected new/wider Venus property context')
  for p in expected:
   if p.startswith('/etc/'):need(old_ea.get(str(Path(p).parent)+' security.selinux')==b'u:object_r:vendor_configs_file:s0\0','existing exact config parent label '+p)
  oldcam=A.cat(img,'/lib64/libcamera.so');oldxml=A.cat(img,'/etc/media_codecs.xml');need(h(oldcam)==OLD_CAMERA and h(oldxml)==OLD_XML,'R13 camera/codec xml preimage')
  anchor=b'    <Include href="media_codecs_c2.xml" />\n';need(oldxml.count(anchor)==1,'R13 XML Include anchor');newxml=oldxml.replace(anchor,anchor+b'    <Include href="media_codecs_flame_venus.xml" />\n');ET.fromstring(newxml)
  replace={'/lib64/libcamera.so':camera.read_bytes(),'/etc/media_codecs.xml':newxml};A.install_existing(img,replace,oldstats,oldmaps,paths,old_ea,allmap,dst)
  cmds=[]
  for p,data in pay.items():
   f=tempdata(data);files.append(f);l=tempdata(('u:object_r:'+expected[p]+':s0\0').encode());files.append(l)
   mode='0100755' if p.startswith('/bin/') else '0100644';cmds.extend([f'write {fd_path(f)} {p}',f'set_inode_field {p} mode {mode}',f'set_inode_field {p} uid 0',f'set_inode_field {p} gid 0',f'ea_set -f {fd_path(l)} {p} security.selinux'])
  result=A.rows_from(A.run(img,cmds,True),cmds)
  for cmd,r in result.items():
   if cmd.startswith('write '):need(re.fullmatch(r'Allocated inode: [0-9]+\s*',r) is not None,('write failure',cmd,r))
   else:need(r.strip()=='',('metadata failure',cmd,r))
  A.fsck(img);nd,ne=A.inventory(img);need(set(nd)==set(dirs) and set(ne)==set(entries)|set(expected),'unrelated path inventory drift');newpaths=paths+sorted(expected);st=A.st(img,newpaths);ea=A.eavalues(img,st);maps=A.mapping(img,allmap+sorted(expected));parents={str(Path(p).parent) for p in expected}
  for p in paths:
   if p in replace:A.check_invariants(oldstats[p],st[p]);need(A.cat(img,p)==replace[p],'exact replacement '+p)
   elif p in parents:
    x,y=meta(oldstats[p]),meta(st[p]);need(x[:7]==y[:7] and x[8]==y[8],'parent identity drift '+p)
   else:need(oldstats[p]==st[p] and (p not in oldmaps or oldmaps[p]==maps[p]),'unrelated metadata/block map drift '+p)
   if p!='/' and p not in replace:need(entries[p]==ne[p] or p in parents and entries[p][:4]==ne[p][:4],'old entry drift '+p)
  need(all(ea.get(k)==v for k,v in old_ea.items()),'old xattrs drift');payload_receipt={}
  for p,data in {**replace,**pay}.items():
   need(A.cat(img,p)==data,'payload byte readback '+p);m=meta(st[p]);need(int(m[7])==len(data),'size readback '+p)
   if p in expected:
    lab=('u:object_r:'+expected[p]+':s0\0').encode();need(ea[p+' security.selinux']==lab and A.attrs(st[p])=={'security.selinux':str(len(lab))} and m[1]=='regular' and m[2]==('0755' if p.startswith('/bin/') else '0644') and m[4:7]==('0','0','0') and m[8]=='1','new metadata/label '+p)
   payload_receipt[p]={'sha256':h(data),'bytes':len(data),'inode':m[0],'mode':m[2],'uid':m[4],'gid':m[5]}
  # Authenticated protected stock files and entire unchanged data map; policy changes prohibited.
  protected=L['protected'];need(set(protected)=={'/etc/selinux/vendor_sepolicy.cil','/etc/selinux/vendor_file_contexts','/etc/selinux/vendor_property_contexts','/bin/hw/vendor.qti.media.c2@1.0-service','/etc/init/vendor.qti.media.c2@1.0-service.rc','/etc/media_codecs_c2.xml','/etc/vintf/manifest.xml'} and all(HEX.fullmatch(x) for x in protected.values()),'exact protected path/hash set')
  for p,hv in protected.items():need(h(A.cat(img,p))==hv,'protected file changed '+p)
  unchanged=A.unmodified_blocks(oldstats,oldmaps,set(replace)|parents)
  afterfree=free(fd);need(afterfree['inodes']==oldfree['inodes']-len(expected) and afterfree['blocks']>=0 and afterfree==L['free_after'],'inode/block accounting')
  fwd=dst/'r13-to-r15.delta.bin';inv=dst/'r15-to-r13.delta.bin';hc=hashlib.sha256();hb=hashlib.sha256();n=0
  with fwd.open('xb') as fw,inv.open('xb') as iv:
   for off,raw in source_chunks():
    cur=os.pread(fd,len(raw),off);need(len(cur)==len(raw),'read final block');hc.update(cur);hb.update(raw)
    if cur==raw:continue
    for i in range(0,len(raw),B):
     a,b=raw[i:i+B],cur[i:i+B]
     if a==b:continue
     o=off+i;need(o//B not in unchanged,'delta touches protected data block');fw.write(struct.pack('<I',o)+b);iv.write(struct.pack('<I',o)+a);n+=1
  need(hb.hexdigest()==BASE and hc.hexdigest()==sha_file(img) and fwd.stat().st_size==inv.stat().st_size==n*(B+4),'delta final hash')
  need(hc.hexdigest()==L['target_sha256'] and sha_file(fwd)==L['forward_sha256'] and sha_file(inv)==L['inverse_sha256'] and n==L['records'],'candidate differs from independently reviewed exact target/deltas')
  # Independent forward/inverse replay from streamed R13 source and final candidate.
  dforward={};dinverse={}
  for path,target in [(fwd,dforward),(inv,dinverse)]:
   data=path.read_bytes();last=-1
   for i in range(0,len(data),4100):o=struct.unpack_from('<I',data,i)[0];need(last<o<N and o%B==0,'delta replay offset');target[o]=data[i+4:i+4100];last=o
  need(set(dforward)==set(dinverse),'forward/inverse block set');hh1=hashlib.sha256();hh2=hashlib.sha256()
  for off,base in source_chunks():
   candidate=os.pread(fd,len(base),off);f=bytearray(base);i=bytearray(candidate)
   for p in range(0,len(base),B):
    if off+p in dforward:f[p:p+B]=dforward[off+p];i[p:p+B]=dinverse[off+p]
   need(bytes(f)==candidate and bytes(i)==base,'roundtrip block mismatch');hh1.update(f);hh2.update(i)
  need(hh1.hexdigest()==hc.hexdigest() and hh2.hexdigest()==BASE,'roundtrip SHA')
  receipt={'scope':'offline exact no-CIL delta; no device or auto hardware activation','source_sha256':BASE,'target_sha256':hc.hexdigest(),'bytes':N,'records':n,'forward_sha256':sha_file(fwd),'inverse_sha256':sha_file(inv),'delta_bytes':fwd.stat().st_size,'free_before':oldfree,'free_after':afterfree,'unchanged_original_paths':len(entries)-len(replace)-len(parents),'new_payloads':payload_receipt,'unchanged_protected':protected,'no_policy_change':True,'roundtrip':True,'fsck':True}
  with (dst/'vendor-receipt.json').open('x') as f:json.dump(receipt,f,indent=2,sort_keys=True);f.write('\n')
  print(json.dumps(receipt,sort_keys=True))
 finally:
  for x in files:os.close(x)
  os.close(fd)
if __name__=='__main__':main()
