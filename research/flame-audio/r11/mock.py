"""Run packaged ps1 scripts against local transports. Never call real adb or fastboot."""
from pathlib import Path as P
import tempfile,os,sys,subprocess,shutil
shell=os.environ.get('PWSH','pwsh')
src=P(__file__).resolve().parent
adb=r'''#!/usr/bin/env python3
from pathlib import Path as P
import os,sys
args=sys.argv[1:];case=os.environ.get("CASE")
if args==['devices']:
 print('List of devices attached\nMOCKDEVICE\tdevice')
 if case=='many':print('OTHER\tdevice')
 sys.exit()
if args[-1]=='root' and case=='denied':print('adbd cannot run as root in production builds');sys.exit()
if args[-1]=='root':P('rootflag').touch();sys.exit()
if args[-1]=='unroot':P('rootflag').unlink();sys.exit()
if args[-1]=='wait-for-device':sys.exit()
assert args[:3]==['-s','MOCKDEVICE','shell']
cmd=args[3]
with open('commands','a') as f:print(cmd,file=f)
if cmd=='id -u':print('0' if P('rootflag').exists() else '2000')
if cmd=='getprop ro.debuggable':print('0')
if cmd.startswith('cat /proc/asound'):sys.exit(1)
if cmd.startswith('tinymix') and (case=='missing' or (case in ('rooted','decline','denied') and not P('rootflag').exists())):print('Failed to open mixer');sys.exit(19)
val={'getprop ro.product.device':'coral' if case=='model' else 'flame',
 'getprop ro.boot.slot_suffix':'_a' if case=='slot' else '_b',
 'getprop sys.boot_completed':'1','getenforce':'Enforcing',
 'uname -r':'6.18.39-4k-g3dd93d5f1d92-dirty',
 'cat /proc/asound/cards':' 0 [GooglePixel4   ]: sm8150 - Google-Pixel-4\n                      Google-Pixel-4',
 "tinymix -D 0 'Instance ID Support'":'Instance ID Support: On',
 'getprop init.svc.vendor.audio-hal':'running','getprop init.svc.audioserver':'running'}
if cmd in val:print(val[cmd])
if cmd.endswith("'Flame Media Result'"):
 if case=='previous':print('Invalid mixer control');sys.exit(1)
 v=P('state').read_text() if P('state').exists() else '11 0 0 0 0 0 0 0 0 0 0 0 0'
 print('Flame Media Result: '+v+(' (range 0->2147483647)' if case=='normal' else ' (dsrange 0->2147483647)'))
if 'Flame Media Command' in cmd:
 m=int(cmd[-1])
 if case=='stale':sys.exit(0)
 if case=='busy':P('state').write_text('11 1 1 9 16 16 0 0 0 0 0 0 0');sys.exit(1)
 if case=='oob':P('state').write_text('11 1 1 36 121 16 0 0 0 2 0 0 1');sys.exit(1)
 if case=='reject':P('state').write_text('11 1 1 24 22 16 255 0 0 2 5 0 1');sys.exit(1)
 if case=='badclose':P('state').write_text('11 1 1 29 0 16 1023 110 0 2 5 0 0');sys.exit()
 if case=='badgate':P('state').write_text('11 1 1 29 0 16 1023 0 0 1005 5 0 0');sys.exit()
 P('state').write_text('11 1 1 29 0 16 1023 0 0 2 5 0 0' if m==1 else '11 2 2 29 0 24 2041 0 0 2 1 0 0')
'''
fast=r'''#!/usr/bin/env python3
from pathlib import Path as P
import sys,os
a=' '.join(sys.argv[1:])
with open('fastlog','a') as f: print(a,file=f)
if a=='devices':print("MOCKDEVICE\tfastboot")
elif 'getvar' in a:
 k=a.split()[-1]
 print(k+': '+{'product':'flame','unlocked':'yes','version-bootloader':'Pixel','current-slot':'a'}[k])
else:sys.exit(5)
'''
with tempfile.TemporaryDirectory(prefix='R8 test ') as td:
 root=P(td)
 shutil.copytree(src,root/'test')
 for n,s in [('adb.exe',adb),('fastboot.exe',fast)]:
  p=root/n;p.write_text(s);p.chmod(0o755)
 env=os.environ.copy();env['PATH']=str(root)+os.pathsep+env['PATH'];env['POWERSHELL_TELEMETRY_OPTOUT']='1'
 def run(ps,*args):
  a=subprocess.run([shell,'-NoLogo','-NoProfile','-File',str(root/'test'/ps),*args],capture_output=True,encoding='utf8',env=env,timeout=45,input=("YES" if case in ("rooted","missing","denied") else "NO")+"\n")
  return a.returncode,a.stdout+a.stderr
 for case in ['model','slot','many','decline','denied','missing','busy','rooted','normal','reject','badclose','stale','badgate','oob']:
  env['CASE']=case
  for f in ['state','commands','rootflag']:(root/'test'/f).unlink(missing_ok=True)
  code,log=run('Test-Audio.ps1')
  p=root/'test/commands';cmds=p.read_text() if p.exists() else ''
  writes=[x for x in cmds.splitlines() if "Command'" in x]
  assert len(writes)==(2 if case in ('normal','rooted') else 1 if case in ('busy','reject','stale','badgate','badclose','oob') else 0),(case,log,cmds)
  assert (code==0)==(case in ('normal','rooted')) and ('PASS mode=2' in log)==(case in ('normal','rooted')),(case,code,log)
  if case=='denied':assert 'production builds' in log and 'After reconnect uid=2000' in log,log
  if case=='missing':assert 'ADB restored uid=2000' in log and 'flame_r9_stage' in cmds and 'aprbus' in cmds and 'devices_deferred' in cmds and 'UID 0' in log,log
  if case=='oob':assert 'CORE 注册' in log and 'errno=121' in log
  if case=='reject':assert 'errno=22' in log
  assert not (root/'test/rootflag').exists()
  if case=='rooted':assert 'ADB restored uid=2000' in log
  print(case,'OK',code,len(writes),'commands')
