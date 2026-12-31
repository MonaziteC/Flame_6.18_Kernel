#!/usr/bin/env python3
"""No raw-image writing. Construct only the exact reviewed overlay, never import a donor image."""
import hashlib,json,os,sys
from pathlib import Path as P
here=P(__file__).resolve().parent; root=here.parent
w=P(sys.argv[1]).resolve(); out=here/'final-overlay';out.mkdir(exist_ok=True)
b=w/'f15-tree';n=w/'r2-tree'
def H(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def one(s,k,v):
 if s.count(k)!=1:raise ValueError(k)
 return s.replace(k,v,1)
for x,h in [('vendor_Flame_R23-F15.img','a592ec9f59cf13412f067faaa1d200abd5b2f0312812b7ba4ed280e54d26c66d'),('vendor-r2.img','954759aa95818bdb95fa63c55ac12c8c087da9d85028816fa867d8eb1d06339e')]:
 assert H(w/x)==h,x
A=set("""bin/flame_sensor_seed bin/flame_ssc_gate bin/flame_sscrpcd bin/hw/android.hardware.camera.provider@2.4-service_64 etc/init/flame-sensor-seed.rc lib64/android.hardware.camera.device@3.3.so lib64/android.hardware.camera.device@3.4.so lib64/android.hardware.camera.device@3.5.so lib64/libcamera lib64/libcamera-base.so lib64/libcamera.so lib64/libcamera/ipa lib64/libcamera/ipa/ipa_soft_simple.so lib64/libcamera/ipa/ipa_soft_simple.so.sign lib64/libflame_camera_metadata.so lib64/libflame_chre_sdsp.so lib64/libflame_exif.so lib64/libflame_mapper5.so share share/libcamera share/libcamera/ipa share/libcamera/ipa/simple share/libcamera/ipa/simple/uncalibrated.yaml""".split())
C=set("""etc/init/android.hardware.camera.provider@2.7-service-google.rc etc/init/init.flame618.rc etc/init/vendor.sensors.sscrpcd.rc etc/init/android.hardware.sensors@2.0-service-multihal.rc etc/selinux/vendor_file_contexts etc/selinux/vendor_property_contexts etc/selinux/vendor_sepolicy.cil etc/ueventd.rc etc/vintf/manifest/android.hardware.camera.provider@2.7-service-google.xml lib64/hw/camera.msmnile.so""".split())
for p in A:assert not (b/p).exists()
for p in C:assert (b/p).is_file()
p='etc/selinux/vendor_sepolicy.cil'
cil=(b/p).read_text()
assert H(b/p)=='5caaf89425af5d550d19e1f1b7f40f70923b5f15f60afdac20c6ad8d018f7cdc' and H(n/p)=='fcba2d35513aa8e467189e4205c3b0bb60a375b3ea6039b7558b6174a1a9748d'
for name in ['name','state']:
 k=f'(genfscon sysfs "/devices/platform/soc/5c00000.remoteproc/remoteproc/remoteproc0/{name}" (u object_r sysfs_ssr ((s0) (s0))))'
 cil=one(cil,k,k.replace('sysfs_ssr','vendor_flame_slpi_gate_'+name))
donor=(n/p).read_text();mark='; Private helper with no block open/read/write, no mount, no RPC, no HAL changes.'
assert donor.count(mark)==1
bad=('vendor_flame_slpi_start','vendor_flame_slpi_worker_prop','vendor_flame_slpi_manual_marker')
def clean(s):return ''.join(l for l in s.splitlines(keepends=True) if not any(k in l for k in bad))
fc=[];ex={}
cil=cil.rstrip()+'\n\n'+clean(donor[donor.index(mark):])
k='(allow vendor_init_202604 vendor_flame_slpi_gate_state (file (getattr open read)))'
cil=one(cil,k,k.replace('open read','open read write'))
(out/'vendor_sepolicy.cil').write_text(cil);ex[p]=out/'vendor_sepolicy.cil'
for p in ['etc/selinux/vendor_file_contexts','etc/selinux/vendor_property_contexts']:
 s=(n/p).read_text();base=(b/p).read_text();assert s.startswith(base)
 dest=out/P(p).name;dest.write_text(base+clean(s[len(base):]));ex[p]=dest
for prefix,files in [('ssc-seed', ['bin/flame_sensor_seed','etc/init/flame-sensor-seed.rc']),('ssc-rpc',['bin/flame_ssc_gate','bin/flame_sscrpcd','etc/init/init.flame618.rc','etc/init/vendor.sensors.sscrpcd.rc','etc/init/android.hardware.sensors@2.0-service-multihal.rc']),('camera/artifact',['lib64/libcamera.so'])]:
 for p in files:ex[p]=root/prefix/P(p).name
assert H(ex['lib64/libcamera.so'])=='8b9c4ab73876a80acac0042ae1151e18b62a45d0a695d385d6605f487efa768f'
rows=[]; pins={}
for p in sorted(A|C):
 s=ex.get(p,n/p); assert s.exists() and not s.is_symlink(),s
 if s.is_file():pins[p]=H(s)
 rows.append({'path':p,'op':'add' if p in A else 'replace','kind':'directory' if s.is_dir() else 'regular','source':str(s),'sha256':pins.get(p), 'metadata_image': 'vendor-r2.img' if p in A else 'vendor_Flame_R23-F15.img'})
manifest={'base_image':'vendor_Flame_R23-F15.img','base_sha256':'a592ec9f59cf13412f067faaa1d200abd5b2f0312812b7ba4ed280e54d26c66d','donor_sha256':'954759aa95818bdb95fa63c55ac12c8c087da9d85028816fa867d8eb1d06339e','added':sorted(A),'changed':sorted(C),'removed':[],'entries':rows,'reviewed_payload_sha256':pins}
(here/'final-manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
print(f'{len(A)} added, {len(C)} changed, {len(pins)} exact files plus {len(rows)-len(pins)} directories. No raw image produced.')
