#!/usr/bin/env python3
"""Offline integration gates; no adb, no mounts, no device or filesystem writes.

Three different checks: gold verifies an actual sound-confirmed template;
vendor checks the extracted candidate against F15 and reviews new init paths;
delta verifies the binary, not DTS text, for a narrowly scoped amp-only fix.
A static PASS is not evidence of sound, camera frames, or sensor events.
"""
import argparse, hashlib, json, os, re, stat, struct, sys
from pathlib import Path
from collections import Counter
H=lambda b:hashlib.sha256(b).hexdigest()
GOLD={'kernel':'e4b248a9d276f98ee90b40ab5ec8e43b1055dadfabf9c5bc56280651c76296fd','ramdisk':'a443971b11c758ff10c6abff660d82165e8fbc74f3a3a223744b3f1e8cdaa0b1','dtb':'4754302c5ca655647340736b4de58df9c2a90927a1335877b35c08ba85f03009','image':'19def6de88aceada676add2132501a73ffd2c02e50c2d33ee5f09e6b6790430d'}
LOCKED={'bin/flame_audio_persist_check':'94bcf225c08e8f306a3de70bf02a554156a55842e29977c1dd03fade7396f16d','etc/init/init.flame-audio-persist.rc':'82cb18ca34725b2a7743e0b6ca6eb6f03f628e86828e496fe59dee58c53e7b95','etc/init/init.flame618.rc':'8535c3f848508e0be4494e106b084c76fdb93e26231309a5062aee959d9e35cd','etc/init/flame_memfd.rc':'65f8a1b73609d25a9a67990bbfd38c8ad8a10e30994afe8697712294a21004ad','etc/init/android.hardware.audio.service.rc':'89e9075daa9a251614f3b58bd1181f824767689b1902c0f147c7f795444f4f1b'}
def boot(p):
 with p.open('rb') as f:
  h=f.read(4096)
  if len(h)!=4096 or h[:8]!=b'ANDROID!' or struct.unpack_from('<II',h,36)!=(4096,2) or struct.unpack_from('<I',h,1644)[0]!=1660: raise ValueError('not expected Android boot v2')
  size=p.stat().st_size; expected=4096; meas={}; boot_id=hashlib.sha1()
  for at,key in zip((8,16,24,1632,1648),('kernel','ramdisk','second','recovery-dtbo','dtb')):
   n=struct.unpack_from('<I',h,at)[0]; pad=(-n)%4096
   if expected+n+pad>size: raise ValueError('short boot image')
   z=hashlib.sha256()
   for offset in range(0,n,1048576):
    d=f.read(min(n-offset,1048576)); z.update(d); boot_id.update(d)
   boot_id.update(struct.pack('<I',n)); meas[key]=z.hexdigest()
   expected+=n+pad
   if any(f.read(pad)): raise ValueError('non-zero boot pad')
  if size!=expected or h[576:596]!=boot_id.digest(): raise ValueError('boot image length or id mismatch')
  f.seek(0); meas['image']=hashlib.file_digest(f,'sha256').hexdigest()
 return meas
def fdt(raw):
 if len(raw)<40:raise ValueError('short FDT')
 m,sz,s,t,_,version,_,_,ts,ss=struct.unpack_from('>10I',raw)
 if m!=0xd00dfeed or sz!=len(raw) or version<17 or s+ss>sz or t+ts>sz:raise ValueError('bad FDT')
 tree={}; parts=[]; i=s; end=s+ss
 while i+4<=end:
  tok=struct.unpack_from('>I',raw,i)[0];i+=4
  if tok==1:
   j=raw.index(0,i,end);name=raw[i:j].decode();i=(j+4)&~3
   if (not parts and name) or (parts and not name) or '/' in name:raise ValueError('bad node')
   parts.append(name);key='/'.join(parts) or '/'
   if key in tree:raise ValueError('duplicate node')
   tree[key]={}
  elif tok==2:
   if not parts:raise ValueError('end without node')
   parts.pop()
  elif tok==3 and parts:
   n,j=struct.unpack_from('>II',raw,i);i+=8
   if j>=ts or i+n>end:raise ValueError('overrun')
   k=raw[t+j:raw.index(0,t+j,t+ts)].decode();props=tree['/'.join(parts) or '/']
   if k in props:raise ValueError('duplicate property')
   props[k]=raw[i:i+n];i=(i+n+3)&~3
  elif tok==4: pass
  elif tok==9 and not parts: return tree
  else:raise ValueError('malformed FDT')
 raise ValueError('missing end')
def check_delta(before,after):
 before_bytes,after_bytes=before.read_bytes(),after.read_bytes()
 a,b=fdt(before_bytes),fdt(after_bytes)
 def reservations(raw):
  h=struct.unpack_from('>10I',raw); i=h[4]; out=[]
  if i%8 or i<40:raise ValueError('reserve map start')
  while i+16<=h[2]:
   pair=struct.unpack_from('>2Q',raw,i);i+=16
   if pair==(0,0):return h[5:8],out
   out.append(pair)
  raise ValueError('no reserve map terminator')
 metadata_ok=reservations(before_bytes)==reservations(after_bytes)
 changed={(n,p) for n in a.keys()|b.keys() for p in a.get(n,{}).keys()|b.get(n,{}).keys() if a.get(n,{}).get(p)!=b.get(n,{}).get(p)}
 amps=[n for n,v in b.items() if b'cirrus,cs35l36' in v.get('compatible',b'').split(b'\0')]
 errors=[]
 if H(before_bytes)!='125137864b50d4a73551bf6eb1878acb64b24ba81ea8653df1f1ae2c98757ee7':errors.append('input not the actual failed DTB')
 if not metadata_ok:errors.append('DT version, boot CPU or reservation table changed')
 if H(after_bytes)!='15be05320d38f91f40d232665d40424557b9f1d0db6bd8689470b4c1188fe310':errors.append('result not the independently verified amp-only repair')
 if len(amps)!=2 or a.keys()!=b.keys():errors.append('node inventory changed or not exactly two CS35L36')
 allowed=set()
 for n in amps:
  def u(k):return int.from_bytes(b[n].get(k,b''),'big')
  if {k for k in ('cirrus,safe-volume-clamp','cirrus,multi-amp-mode') if b[n].get(k)!=b''}:errors.append(n+' missing boolean protection')
  if u('cirrus,temp-warn-threshold')!=1 or u('cirrus,boost-ctl-millivolt')!=10000 or u('cirrus,boost-peak-milliamp')!=3700:errors.append(n+' not board protected limits')
  for k in ('cirrus,boost-ctl-millivolt','cirrus,boost-peak-milliamp'):allowed.add((n,k))
 if not changed or not changed<=allowed:errors.append('no repair or unintended DT property changes')
 return errors,dict(changed=sorted(changed),scope='amp-only binary delta; NOT complete DTB parity')
def hash_file(path):
 with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def snap(root):
 tree={}
 for parent,dirs,files in os.walk(root,followlinks=False):
  for k in dirs+files:
   p=Path(parent,k);r=p.relative_to(root).as_posix(); mode=p.lstat().st_mode
   if stat.S_ISLNK(mode):v=('link',os.readlink(p))
   elif stat.S_ISREG(mode):v=('file',hash_file(p))
   elif stat.S_ISDIR(mode):v=('dir','')
   else:v=('special',mode)
   tree[r]=v
 return tree
EARLY_RC=('c91017bc3430bf112ffa90b8da376195d94948c4970a5ea3d03429bcbd14a43e', '26e57da2eaa39f47988c6cd39bf63fdc3851d9dedf5def6b1fae300c3e49b84b')
PASSIVE_RC=('21848e1c91d7d55353da0e2a08d4b791c3f132934b5ac062c3e06538b5f154ec','1c314e3bef5ea763f333ae5d75612eb4ccb471b598adb456526466366383c899')
def rc_find(path,content):
 # Init comments cannot be used to bypass checks; actions are not shell code.
 body='\n'.join(line.strip() for line in content.splitlines() if line.strip() and not line.lstrip().startswith('#'))
 err=[]; condition=''
 if path=='etc/init/flame-sensor-seed.rc' and H(content.encode())==EARLY_RC[0]:return []  # separately pinned ELF and exact bounded single canonical RO rc
 for line in body.splitlines():
  if line.startswith('on '):condition=line
  if line.startswith('service '):condition=''
  if re.search(r'^(?:mount|umount|umount_all|mount_all)\b|^write\s+\S*remoteproc|^setprop\s+(?:vendor\.flame\.audio\.|ctl\.)|^(?:stop|restart)\s+(?:audioserver|vendor\.audio-hal)\b',line):err.append('extra mount, DSP or audio owner in '+path+': '+line)
  if re.search(r'(?:^|/)flame_slpi_start\b',line):err.append('secondary SLPI-start worker in '+path)
  if line.startswith(('exec_start ','start ')) and re.search(r'flame-sensor-(?:guard|seed)\b',line):
   required={'property:sys.boot_completed=1','property:vendor.flame.audio.persist_stage=ready','property:ro.product.vendor.device=flame','property:ro.boot.flame_sensor_registry=1'}
   if not required<=set(condition.split()):err.append('seed not gated by F15 ready/boot/board/opt-in in '+path)
  if line.startswith(('start ','stop ','restart ')) and ('$' in line or 'audioserver' in line or 'vendor.audio' in line):
   if (path,line)!=('etc/init/vendor.sensors.sscrpcd.rc','stop ${vendor.flame.sensor.finish_stop_service:-vendor.sensors}'):err.append('dynamic or audio service target in '+path)
 return err
def vendor(base,cand,allow):
 a,b=snap(base),snap(cand); errors=[]
 if allow.get('removed')!=[]:errors.append('removals never approved')
 added,removed,changed=sorted(b.keys()-a.keys()),sorted(a.keys()-b.keys()),sorted(p for p in a.keys()&b.keys() if a[p]!=b[p])
 if removed:errors.append('removed paths: '+str(removed))
 if set(added)!=set(allow['added']) or set(changed)!=set(allow['changed']):errors.append('missing or surplus camera/SSC paths')
 for p,h in LOCKED.items():
  if a.get(p)!=('file',h):errors.append('F15 reference mismatch '+p);continue
  if b.get(p)==('file',h):continue
  # #4 may append its independent event after the untouched F15 actions.
  if p=='etc/init/init.flame618.rc' and b.get(p,('',))[0]=='file':
   orig=(base/p).read_bytes(); out=(cand/p).read_bytes()
   if out.startswith(orig):
    tail=out[len(orig):].decode(); actions=[x.strip() for x in tail.splitlines() if x.strip() and not x.lstrip().startswith('#')]
    if actions and actions[0].startswith('on post-fs-data') and not any(x.startswith(('exec ','exec_start ','write ','wait ','wait_for_prop ')) for x in actions):
     errors.extend(rc_find(p,tail));continue
  errors.append('F15 locked payload differs '+p)
 for p in set(added+changed):
  if p.startswith('etc/init/') and p.endswith('.rc') and p not in LOCKED:
   errors+=rc_find(p,(cand/p).read_text())
 for p in ['etc/selinux/vendor_property_contexts','etc/selinux/vendor_file_contexts','etc/ueventd.rc']:
  x,y=(r/p for r in (base,cand))
  if (y.read_bytes()!=x.read_bytes() and not y.read_bytes().startswith(x.read_bytes())):errors.append('existing declarations changed '+p)
 # This pair of labels narrows the read-only observer to two leaves. ALLOW original
 # vendor_init to write only the state leaf; never grant SSC permission to start.
 cil=(cand/'etc/selinux/vendor_sepolicy.cil').read_text()
 for name in ('name','state'):
  path='/devices/platform/soc/5c00000.remoteproc/remoteproc/remoteproc0/'+name
  rows=[x for x in cil.splitlines() if x.startswith('(genfscon sysfs "'+path+'"')]
  if rows!=[f'(genfscon sysfs "{path}" (u object_r vendor_flame_slpi_gate_{name} ((s0) (s0))))']:errors.append('unexpected physical SLPI label '+name)
  writers=[x for x in cil.splitlines() if x.startswith('(allow ') and (' vendor_flame_slpi_gate_'+name+' (file (') in x and 'write' in x]
  if writers!=(['(allow vendor_init_202604 vendor_flame_slpi_gate_state (file (getattr open read write)))'] if name=='state' else []):errors.append('wrong SLPI writers '+name)
 if any(k in cil for k in ('vendor_flame_slpi_start','vendor_flame_slpi_worker_prop','vendor_flame_slpi_manual_marker')):errors.append('retired SLPI worker declarations retained')
 pc=(cand/'etc/selinux/vendor_property_contexts').read_text()
 need='vendor.flame.sensor.finish_stop_service u:object_r:vendor_flame_ssc_ready_prop:s0 exact enum vendor.sensors vendor.flame-ssc-wait'
 if [l for l in pc.splitlines() if l.startswith('vendor.flame.sensor.finish_stop_service ')]!=[need]:errors.append('unconstrained SSC stop target')
 if [l for l in cil.splitlines() if l.startswith('(allow ') and ' vendor_flame_ssc_ready_prop (property_service (set)))' in l]!=['(allow vendor_flame_ssc_gate vendor_flame_ssc_ready_prop (property_service (set)))']:errors.append('unconfined SSC stop target setter')
 pair=(b.get('etc/init/flame-sensor-seed.rc',('',None))[1],b.get('bin/flame_sensor_seed',('',None))[1])
 if pair not in (EARLY_RC,PASSIVE_RC):errors.append('not an independently reviewed seed rc/ELF pair')
 required={'bin/flame_sensor_seed','bin/hw/android.hardware.camera.provider@2.4-service_64','etc/init/flame-sensor-seed.rc','lib64/libcamera.so','lib64/libcamera/ipa/ipa_soft_simple.so','lib64/libcamera/ipa/ipa_soft_simple.so.sign'}
 if required-set(added):errors.append('missing required integration files '+str(sorted(required-set(added))))
 # A release manifest is provided by the integration owner after peer review;
 # absent data is a BLOCK, never acceptance of the bytes being inspected.
 pins=allow.get('reviewed_payload_sha256',{})
 changed_files={n for n in added+changed if b[n][0] in ('file','link')}
 if not changed_files<=set(pins):errors.append('missing independently reviewed final identities '+str(sorted(changed_files-set(pins))))
 for n,h in pins.items():
  if n not in b or b[n][1]!=h:errors.append('not the reviewed linked payload '+n)
 return errors,{'added':added,'removed':removed,'changed':changed,'note':'Payload audit; also compare image-level ownership, xattrs, compiled policy and hashes.'}
def run():
 p=argparse.ArgumentParser();s=p.add_subparsers(dest='cmd',required=True)
 z=s.add_parser('gold');z.add_argument('ram',type=Path)
 z=s.add_parser('delta');z.add_argument('before',type=Path);z.add_argument('after',type=Path)
 z=s.add_parser('vendor');z.add_argument('base',type=Path);z.add_argument('candidate',type=Path);z.add_argument('allow',type=Path)
 x=p.parse_args()
 if x.cmd=='gold': result=boot(x.ram); errs=[k+' differs' for k,h in GOLD.items() if result.get(k)!=h]
 elif x.cmd=='delta':errs,result=check_delta(x.before,x.after)
 else:errs,result=vendor(x.base,x.candidate,json.loads(x.allow.read_text()))
 print(json.dumps(dict(result=result,errors=errs),indent=2));return 1 if errs else 0
if __name__=='__main__':
 try: sys.exit(run())
 except (OSError,ValueError,KeyError,struct.error) as e:sys.exit('BLOCK: '+str(e))
