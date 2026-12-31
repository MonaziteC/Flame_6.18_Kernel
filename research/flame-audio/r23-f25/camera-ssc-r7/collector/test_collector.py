#!/usr/bin/env python3
from pathlib import Path
import os, sys, re, subprocess, tempfile, shutil, time
from concurrent.futures import ThreadPoolExecutor
root=Path(__file__).resolve().parent
from trace_r7 import CrashKeeper, ScopedTrace, PKG
def pure():
 k=CrashKeeper();r=k.reader("live")
 def l(pid,msg,ts="12-14 04:12:01.100"):return ('%s %d %d E AndroidRuntime: %s\n'%(ts,pid,pid,msg)).encode()
 # Interleaving stacks with different PIDs and an unknown-package flood; arbitrary split chunk boundaries.
 data=b''.join([l(101,'FATAL EXCEPTION: main'),l(102,'FATAL EXCEPTION: main'),l(102,'Process: org.protonaosp.elmyra, PID: 102'),
 l(101,'Process: '+PKG+', PID: 101'),l(102,'Caused by: java.lang.IndexOutOfBoundsException'),l(101,'Caused by: java.lang.IllegalArgumentException: CAM_ONLY'),l(101,'    at some.LastFrame.HERE(Src.java:20)')])
 for i in range(0,len(data),13):r.put(data[i:i+13])
 r.checkpoint();s=k.render();assert 'CAM_ONLY' in s and 'LastFrame.HERE' in s and 'pid=101' in s
 r.close();s=k.render(True);assert 'elmyra' in s and 'CAM_ONLY' not in s
 assert 'com.google.android.GoogleCamera:1' in s
 print('pure interleaving/checkpoint/duplicate test PASS',flush=True)
def check(mode):
 with tempfile.TemporaryDirectory(prefix='flame-r7-e2e-') as tmp:
  d=Path(tmp)
  for f in ['collect_r7.py','trace_r7.py','03-Collect-R7.cmd','motion','capture6']:shutil.copy2(root/f,d/f)
  shutil.copy2(root/'mock_adb.py',d/'adb.exe');(d/'adb.exe').chmod(0o755)
  env=dict(os.environ,R7_FIX=str(d/'state'),R7_SCENE=mode);arg=[sys.executable,str(d/'collect_r7.py')]
  if mode=='FAIL':arg+=['--direct-ssc']
  t=time.monotonic();result=subprocess.run(arg,env=env,timeout=125,cwd=d,capture_output=True,text=True);elapsed=time.monotonic()-t
  logs=list(d.glob('Flame-R7-*.txt'));assert len(logs)==1
  s=logs[0].read_text();calls=(d/'state'/'calls').read_text().splitlines()
  assert 'END rc=' in s and 'mock-flame' not in s and elapsed<100,(result.stderr,s[-1300:])
  if mode=='A':
   assert result.returncode==1 and not any(q in ('root','unroot') or q.startswith('push') for q in calls)
  else:
   assert result.returncode==0,(mode,s[-2500:],result.stderr)
   assert all(x in s for x in ['GCAM_SENTINEL_1','GCAM_SENTINEL_2','LastFrame.END','RootCause.HERE','No underlying SoundTriggerModule available','IndexOutOfBoundsException: elmyra','FlameDRM class index: original_errno=13 class_errno=0','android.scaler.availableStreamConfigurations','ftm5 20000','GCam package UID=10187 appId=10187 regular_app_range=True','window_status window=2 complete=1 elapsed_ms=5000'])
   assert 'gcam_pids=7001,7002' in s
   assert sum(q.startswith('am start -W') for q in calls)==2 and 'cmd media.camera watch stop' in calls
   assert any(q.startswith('rm -f /data/local/tmp/flame-r7-motion-') for q in calls)
   assert (d/'state'/'uid').read_text()==('0' if mode=='ROOT' else '2000')
   assert logs[0].stat().st_size<180000
   if mode=='FAIL':
    assert 'status=-997' in s and 'physical6_both_passes=0' in s and 'transport unavailable under ordinary shell' in s
    assert any(q.startswith('rm -f /data/local/tmp/flame-r7-ssc-') for q in calls)
   else:
    assert 'Direct SSC optional diagnostic not requested' in s and not any('/flame-r7-ssc-' in q for q in calls)
   assert 'unrelated flood' not in s
  print(mode,'E2E mock PASS','rc',result.returncode,'size',logs[0].stat().st_size,'adb calls',len(calls),'elapsed',round(elapsed,1),flush=True)
if __name__=='__main__':
 pure()
 with ThreadPoolExecutor(max_workers=3) as e:list(e.map(check,('ROOT','FAIL','A')))

