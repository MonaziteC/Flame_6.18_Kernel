#!/usr/bin/env python3
import sys,os,time
from pathlib import Path
p=Path(os.environ['R6_FIX']);p.mkdir(exist_ok=True,parents=True)
a=sys.argv[1:]
if a[:1]==['-d']:a=a[1:]
if a[:1]==['-s']:a=a[2:]
q=a[1] if a[:1]==['shell'] else ' '.join(a);mode=os.environ.get('R6_SCENE','OK')
with (p/'calls').open('a') as f:f.write(q+'\n')
def uid():
 t=p/'uid';return t.read_text() if t.exists() else ('0' if mode=='ROOT' else '2000')
if a==['get-serialno']:print('mock-flame')
elif a==['root']:(p/'uid').write_text('0')
elif a==['unroot']:(p/'uid').write_text('2000')
elif a[0]=='logcat':
 if '-e' in a: print('01-01 00:00:00.000  5159  101 I syslog: FlameDRM class index: original_errno=13 class_errno=0',flush=True)
 else:
  print(('01-01 00:00:00.000  5159 17037 F HWUI    : Failed to create context, error = EGL_NOT_INITIALIZED\n'
         '01-01 00:00:00.001 17097 17097 F DEBUG   : pid: 5159, ppid: 895, tid: 17037, name: RenderThread >>> com.google.android.GoogleCamera <<<\n'
         '01-01 00:00:00.002 15555 10000 E AndroidRuntime: foreign-app-crash-stack-should-not-appear'),flush=True)
 time.sleep(90)
elif a[:1]==['shell']:
 if q=='getprop ro.product.vendor.device':print('flame')
 elif q=='getprop ro.boot.slot_suffix':print('_a' if mode=='A' else '_b')
 elif q=='getenforce':print('Enforcing')
 elif q=='id -u':print(uid())
 elif q.startswith('uname -r'):print('camssc-r2\n[vendor.flame.sensor.rpc_io]: [1/2/3/4/5/6/7/8/9]')
 elif q.startswith('logcat -b main') and mode=='FAIL':
  sys.stdout.buffer.write(b'X'*1320000);sys.stdout.flush();time.sleep(90)
 elif q.startswith('/data/local/tmp/flame-r6-ssc-'):
  print('QMI permission unavailable' if mode=='FAIL' else 'qmi_six_streams=1');sys.exit(3 if mode=='FAIL' else 0)
 elif q.startswith('/data/local/tmp/flame-r6-motion-'):
  print('motion_core_both_passes=0 physical6_both_passes=0' if mode=='FAIL' else 'motion_core_both_passes=1 physical6_both_passes=1');sys.exit(4 if mode=='FAIL' else 0)
 elif q=='am get-current-user':print('0')
 elif q.startswith('pm path --user'):print('package:/data/app/SomePackage/base.apk')
 elif q=='date +%s':print('1797192726')
 elif q.startswith('pidof '):print('5159')
 elif q.startswith('cmd media.camera watch start'):print('Started watching 0 active clients')
 elif q.startswith('content query'):print('Row: 0 _id=100, mime_type=image/jpeg, _size=1234, width=4032, height=3024, is_pending=0')
 elif q.startswith('am start -W'):print('Status: ok')
 elif q.startswith('dumpsys -t 3 media.camera'):print('CONNECT device 0')
 elif q.startswith('cmd media.camera watch dump'):print('android.sensor.timestamp = 12345678')

