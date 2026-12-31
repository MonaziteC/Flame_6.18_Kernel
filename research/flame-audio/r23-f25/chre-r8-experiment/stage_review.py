#!/usr/bin/env python3
"""Offline vendor-file staging only. Does not edit ext4, policy on device or flash."""
from pathlib import Path as P
import argparse,hashlib,json,subprocess,shutil
H=P(__file__).resolve().parent
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
p=argparse.ArgumentParser()
for s in ['base','r7-reviewed','out','provider','gate']:p.add_argument('--'+s,type=P,required=True)
a=p.parse_args()
assert sha(a.provider)=='a819836be8711cac6203e7a6960a46957927f5b6794c6441d878d04fcebbf004'
assert sha(a.gate)=='209991975ff0124285d89ad0baaf8a5f1e769b239a4e3880d05efa7afda41d12'
a.out.mkdir()
base=a.base
known={'chre_daemon_msm':'9ca0448b7d7f9abf385b5b18b636d564a59c026e560331a637d48998fad2837a',
'chre_daemon_msm.rc':'62bf8694710061d8ee22919877052b2b76b7f6137ab0136070dc3a0a958312a3',
'ueventd.rc':'f16215b9ff09fcfabce1fbc8f5b8c0ac3d0c37e87fd680d2187faf35c7d5e4c0',
'vendor_sepolicy.cil':'206c88d36f2bd478fc9afa0f7043e2132a9a34f74935fdbb69c31af4282e897f'}
for f,v in known.items():assert sha(base/f)==v,f
assert sha(a.r7_reviewed/'flame_ssc_gate')=='7f2d23d2aeb1fb492e4f503d112a9e04af1ddaadf70015090db718f026a38880'
assert sha(a.r7_reviewed/'flame_sscrpcd')=='992ddad87cf120d8c1d163536950f88537ab9badd89986d6573071805dfac184'
assert sha(a.r7_reviewed/'libflame_chre_sdsp.so')=='e08dcf7bae7e41f74cda44e74c82e13460092bb4c908b723bebc2bf0dbea89d9'
def one(s,x,y):
 assert s.count(x)==1,x
 return s.replace(x,y)
rc=(base/'chre_daemon_msm.rc').read_text()
assert rc.count('    user context_hub\n    group wakelock context_hub\n')==1
assert rc.count('    socket chre seqpacket 0660 root context_hub\n')==1
rc=one(rc,'    oneshot\n','''    oneshot
    disabled

# Independent native CHRE candidate, after true R7 registry/accel/gyro
# SUID gate. Never hold HAL release, system-server or init with an exec.
on property:vendor.flame.sensor.finish_stop_service=vendor.flame-ssc-wait && property:vendor.flame.sensor.listener_registered=1 && property:vendor.flame.sensor.ssc_ready=1 && property:vendor.flame.sensor.registry_ready=1 && property:init.svc.vendor.sensors=running && property:ro.boot.flame_sensor_registry=1
    start vendor.chre
''')
(a.out/'chre_daemon_msm.rc').write_text(rc)
rc=(base/'ueventd.rc').read_text()
(a.out/'ueventd.rc').write_text(one(rc,'/dev/fastrpc-sdsp    0400    system    system\n','/dev/fastrpc-sdsp    0440    system    context_hub\n'))
(a.out/'vendor_sepolicy.cil').write_bytes((base/'vendor_sepolicy.cil').read_bytes()+b'\n'+(H/'policy.cil').read_bytes())
shutil.copyfile(a.provider,a.out/'libflmchre.so')
shutil.copy2(a.gate,a.out/'flame_ssc_gate')
subprocess.run(['python3',H/'rebind.py',base/'chre_daemon_msm',a.out/'chre_daemon_msm',a.out/'libflmchre.so'],check=True)
paths={'chre_daemon_msm':'/bin','chre_daemon_msm.rc':'/etc/init','ueventd.rc':'/etc','vendor_sepolicy.cil':'/etc/selinux','flame_ssc_gate':'/bin','libflmchre.so':'/lib64'}
records=[]
for f,d in paths.items():
    old=known.get(f)
    if f=='flame_ssc_gate':old=sha(a.r7_reviewed/f)
    row={'path':d+'/'+f,'expected_old':old,'sha256':sha(a.out/f)}
    if f=='libflmchre.so':row.update(mode='0644',uid=0,gid=0,selinux='u:object_r:vendor_file:s0',new_only=True)
    records.append(row)
(a.out/'review-manifest.json').write_text(json.dumps(records,indent=2)+'\n')
print(json.dumps(records,indent=2))
print('Offline stage only; R7 listener and library checked untouched. New ELF metadata requires ext4 audit and cross review.')
