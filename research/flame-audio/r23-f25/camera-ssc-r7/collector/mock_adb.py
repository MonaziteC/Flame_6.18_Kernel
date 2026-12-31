#!/usr/bin/env python3
import sys,os,time
from pathlib import Path
p=Path(os.environ['R7_FIX']);p.mkdir(exist_ok=True,parents=True)
a=sys.argv[1:]
if a[:1]==['-d']:a=a[1:]
if a[:1]==['-s']:a=a[2:]
q=a[1] if a[:1]==['shell'] else ' '.join(a);mode=os.environ.get('R7_SCENE','OK')
with (p/'calls').open('a') as f:f.write(q+'\n')
def val(name,default):
 t=p/name
 return t.read_text() if t.exists() else default
def uid():return val('uid','0' if mode=='ROOT' else '2000')
def launched():return int(val('launch','0'))
def line(pid,tag,msg,ts='12-14 04:12:00.507',level='E'):
 return '%s %5d %5d %s %s: %s\n'%(ts,pid,pid,level,tag,msg)
def java(pid,pkg,kind,ts):
 return ''.join(line(pid,'AndroidRuntime',x,ts) for x in ['FATAL EXCEPTION: main','Process: '+pkg+', PID: '+str(pid),'java.lang.RuntimeException: '+kind,'    at test.Top.run(Top.java:1)','Caused by: '+kind,'    at test.RootCause.HERE(Root.java:42)','    at test.LastFrame.END(Last.java:99)'])
def other(i):
 p=10000+i;tag='org.protonaosp.elmyra' if i%2 else 'com.google.oslo'
 kind='java.lang.IndexOutOfBoundsException: elmyra' if i%2 else 'java.lang.IllegalStateException: No underlying SoundTriggerModule available'
 return java(p,tag,kind,'12-14 04:12:%02d.%03d'%(i//1000,(i%1000)))
def flood():
 for i in range(1700):sys.stdout.write(other(i))
 sys.stdout.flush()
def follow(fun):
 prev=0;end=time.monotonic()+90
 while time.monotonic()<end:
  new=launched()
  if new>prev:
   for n in range(prev+1,new+1):fun(n)
   prev=new
  time.sleep(.07)
if a==['get-serialno']:print('mock-flame')
elif a==['root']:(p/'uid').write_text('0')
elif a==['unroot']:(p/'uid').write_text('2000')
elif a[0]=='logcat':
 if '-b' in a and 'crash' in a:
  if '-d' in a:
   # Simulate a saturated ring where GCam is no longer present. Live must retain it.
   for i in range(1650,1700):sys.stdout.write(other(i))
  else:
   def emit(n):
    sys.stdout.write(java(7000+n,'com.google.android.GoogleCamera','java.lang.IllegalArgumentException: GCAM_SENTINEL_'+str(n),'12-14 04:12:05.00'+str(n)))
    sys.stdout.flush()
    flood()
   follow(emit)
 elif '-e' in a:
  follow(lambda n:print(line(7000+n,'app_process64','FlameDRM class index: original_errno=13 class_errno=0','12-14 04:12:04.00'+str(n),'I'),flush=True))
 elif 'events' in a:
  follow(lambda n:print(line(100,'am_proc_start','[0,%d,10187,com.google.android.GoogleCamera,activity]'%(7000+n),'12-14 04:12:04.00'+str(n),'I'),flush=True))
 elif '-d' in a:
  if mode=='FAIL':time.sleep(90)
  print('boot: attested SSC tags')
 else:
  def gli(n):
   print(line(7000+n,'MESA','GCam graphics resolved '+str(n),'12-14 04:12:04.00'+str(n),'I'),flush=True)
   for j in range(80):print(line(19000+j,'HWUI','unrelated flood '+('Z'*120),'12-14 04:12:05.222'))
   print(line(9000,'CameraService','Active Camera Clients: none for test'),flush=True)
  follow(gli)
elif a[:1]==['shell']:
 if q=='getprop ro.product.vendor.device':print('flame')
 elif q=='getprop ro.boot.slot_suffix':print('_a' if mode=='A' else '_b')
 elif q=='getenforce':print('Enforcing')
 elif q=='id -u':print(uid())
 elif q.startswith('uname -r'):
  print('6.18.39-4k-g3dd93d5f1d92-dirty-f25-r7')
  if 'cat /proc/modules' in q:print('ftm5 20000 0 - Live 0x0000000000')
 elif q.startswith('/data/local/tmp/flame-r7-ssc-'):
  print('QMI unavailable: permission denied; no labels changed.');sys.exit(3)
 elif q.startswith('/data/local/tmp/flame-r7-motion-'):
  print('window_status window=1 complete=1 elapsed_ms=5000')
  print('window_status window=2 complete=1 elapsed_ms=5000')
  print('motion_core_both_passes=0 physical6_both_passes=0' if mode=='FAIL' else 'motion_core_both_passes=1 physical6_both_passes=1')
  sys.exit(4 if mode=='FAIL' else 0)
 elif q=='am get-current-user':print('0')
 elif q.startswith('cmd package list packages -U'):print('package:com.google.android.GoogleCamera uid:10187')
 elif q.startswith('pm path --user'):print('package:/data/app/SomePackage/base.apk')
 elif q=='date +%s':print('1797192726')
 elif q.startswith('pidof '):sys.exit(1) # GCam not alive by the time of pidof; rely on crash + events
 elif q.startswith('cmd media.camera watch start'):print('Started watching 0 active clients')
 elif q.startswith('cmd media.camera watch stop'):print('Stopped watching all clients.')
 elif q.startswith('content query'):print('No result found.')
 elif q.startswith('am start -W'):
  n=launched()+1;(p/'launch').write_text(str(n))
  print('Status: ok\nActivity: '+('com.android.permissioncontroller/.permission.ui.GrantPermissionsActivity' if n==1 and mode=='ROOT' else 'com.google.android.GoogleCamera/.CameraActivity'))
 elif q=='dumpsys -t 4 media.camera':
  print('android.sensor.info.activeArraySize: [0 0 4032 3024]\nandroid.scaler.availableStreamConfigurations: real characteristics sentinel')
 elif q.startswith('dumpsys -t 3 media.camera'):print('Device 0 is closed, no client instance')
 elif q.startswith('cmd media.camera watch dump'):print('No monitoring information to print.')

