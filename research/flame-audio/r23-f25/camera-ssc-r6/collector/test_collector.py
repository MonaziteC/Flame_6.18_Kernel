#!/usr/bin/env python3
from pathlib import Path
import sys, os, tempfile, subprocess, shutil
from concurrent.futures import ThreadPoolExecutor
root=Path(__file__).resolve().parent
def check(mode):
 with tempfile.TemporaryDirectory(prefix='flame-r6-e2e-') as tmp:
  d=Path(tmp);[shutil.copy2(root/f,d/f) for f in ['collect_r6.py','03-Collect-R6.cmd','motion','capture6']]
  shutil.copy2(root/'mock_adb.py',d/'adb.exe');(d/'adb.exe').chmod(0o755)
  cmd=(d/'03-Collect-R6.cmd').read_text();assert 'py -3 "%~dp0collect_r6.py"' in cmd and 'python "%~dp0collect_r6.py"' in cmd
  env=dict(os.environ,R6_FIX=str(d/'state'),R6_SCENE=mode)
  arg=[sys.executable,str(d/'collect_r6.py')]
  result=subprocess.run(arg,env=env,timeout=125,cwd=d,capture_output=True,text=True);logs=list(d.glob('Flame-R6-*.txt'));assert len(logs)==1
  s=logs[0].read_text();calls=(d/'state'/'calls').read_text().splitlines()
  assert 'END rc=' in s and 'mock-flame' not in s and 'foreign-app-crash' not in s
  if mode=='A':
   assert result.returncode==1 and not any(q in ('root','unroot') or q.startswith('push') for q in calls)
  else:
   assert result.returncode==0,(mode,s[-1300:],result.stderr)
   assert 'confirmed_app_pid_hwui_egl_fatal=5159' in s and 'FlameDRM class index: original_errno=13' in s
   assert ('physical6_both_passes=0' if mode=='FAIL' else 'physical6_both_passes=1') in s
   assert any(q.startswith('rm -f /data/local/tmp/flame-r6-ssc-') for q in calls)
   assert sum(q.startswith('am start -W') for q in calls)==2 and 'cmd media.camera watch stop' in calls
   assert any(q.startswith('rm -f /data/local/tmp/flame-r6-motion-') for q in calls)
   assert (d/'state'/'uid').read_text()==('0' if mode=='ROOT' else '2000')
   assert logs[0].stat().st_size<165000
   if mode=='FAIL':assert 'status=-997' in s and 'bytes omitted' in s
  print(mode,'END-to-END mock PASS','rc',result.returncode,'size',logs[0].stat().st_size,'adb calls',len(calls),flush=True)
with ThreadPoolExecutor(max_workers=3) as e:list(e.map(check,('ROOT','FAIL','A')))

