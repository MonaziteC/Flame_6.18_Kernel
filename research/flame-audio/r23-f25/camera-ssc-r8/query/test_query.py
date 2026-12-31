#!/usr/bin/env python3
from pathlib import Path
import os,sys,subprocess,tempfile,shutil
from concurrent.futures import ThreadPoolExecutor
r=Path(__file__).resolve().parent
def one(mode):
 with tempfile.TemporaryDirectory(prefix='r8-meta-e2e-') as td:
  d=Path(td)
  for n in ('query_r8.py','query.jar','Query-R8.cmd'):shutil.copy2(r/n,d/n)
  shutil.copy2(r/'mock_adb.py',d/'adb.exe');(d/'adb.exe').chmod(0o755)
  e=dict(os.environ,R8_FIX=str(d/'state'),R8_SCENE=mode)
  x=subprocess.run([sys.executable,d/'query_r8.py'],env=e,capture_output=True,text=True,timeout=28)
  logs=list(d.glob('Flame-R8-Query-*.txt'));assert len(logs)==1;s=logs[0].read_text();calls=(d/'state'/'calls').read_text().splitlines()
  assert 'private-mock' not in s and 'END rc=' in s
  assert not any(y in ('root','unroot','reboot') or y.startswith(('am start','am force-stop','install','pm install','reboot ')) for y in calls)
  if mode=='ROOT':
   assert x.returncode==1 and not any(y.startswith(('push','CLASSPATH=')) for y in calls)
  else:
   assert x.returncode==0 and 'firstHardware.video/avc=OMX.phantom.avc index=1' in s and any(y.startswith('rm -f /data/local/tmp/flame_r8_query_') for y in calls)
   if mode=='OK':assert 'Kernel boot ID unchanged.' in s and 'system_server PID unchanged.' in s
   else:assert 'BOOT MARKER CHANGED' in s and 'system_server PID changed' in s
  print(mode,'actual host entry mock PASS',len(calls),'ADB calls',flush=True)
if __name__=='__main__':
 with ThreadPoolExecutor(max_workers=3) as e:list(e.map(one,('OK','ROOT','RESTART')))

