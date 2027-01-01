#!/usr/bin/env python3
"""Host negative tests only. The test executable exits on any unexpected command; no connected device is used."""
import argparse,hashlib,os,shutil,subprocess,sys,tempfile,zipfile,json
from pathlib import Path
from seal_hosts import baseline,require,VENUS,AIR,dig
def run(a):
 orig=baseline(a.base); env=dict(os.environ,POWERSHELL_TELEMETRY_OPTOUT='1',PYTHONDONTWRITEBYTECODE='1')
 with tempfile.TemporaryDirectory() as temp:
  t=Path(temp);d=t/'Flame-R13';d.mkdir()
  for n,b in orig.items():
   p=d/n;p.parent.mkdir(exist_ok=True,parents=True);p.write_bytes(b)
  for n in VENUS|AIR:
   p=d/n;p.parent.mkdir(exist_ok=True,parents=True);shutil.copyfile((a.venus if n in VENUS else a.airbrush)/n,p)
  env.update({'HOME':str(t),'XDG_CACHE_HOME':str(t/'xdg')})
  ast='param([string]$Root) $ErrorActionPreference="Stop"; $c=0; Get-ChildItem -LiteralPath $Root -Filter "*.ps1" -Recurse | ForEach-Object { $tokens=$null;$errors=$null;$null=[Management.Automation.Language.Parser]::ParseFile($_.FullName,[ref]$tokens,[ref]$errors);if($errors){throw ($errors|Out-String)};$c++ }; Write-Output("parsed="+$c)'
  astfile=t/'parse.ps1';astfile.write_text(ast)
  res=subprocess.run([a.pwsh,'-NoProfile','-NonInteractive','-File',str(astfile),'-Root',str(d)],env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,timeout=60)
  require(res.returncode==0 and 'parsed=' in res.stdout,'AST: '+res.stdout)
  print(res.stdout.strip())
  # Real entry via process boundary; existing hashes/non-root and no live hardware. No artificial successful result possible.
  log=t/'invocations';env['MOCK_LOG']=str(log)
  adb=t/'adb.exe';adb.write_text('#!/bin/sh\nprintf "%s\\n" "$*" >> "$MOCK_LOG"\ncase "$*" in "-s FLAME618 get-state") echo offline; exit 0;; *) exit 95;; esac\n');adb.chmod(0o700)
  res=subprocess.run([a.pwsh,'-NoProfile','-NonInteractive','-File',str(d/'Test-R14-Venus-Awake.ps1'),'-Serial','FLAME618','-Reviewed'],env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,timeout=40)
  summaries=list(d.glob('VenusLogs/*/summary.json')); require(len(summaries)==1,'entry did not preserve evidence: '+res.stdout)
  s=json.loads(summaries[0].read_bytes().decode('utf-8-sig')); require(res.returncode!=0 and s['status']=='STOP' and s['native_status']=='NOT_TESTED' and s['sensor_sleep']=='NOT_TESTED','entry failed to stop safely: '+res.stdout)
  calls=log.read_text().splitlines() if log.exists() else []
  require(calls==['-s FLAME618 get-state'] and s['stage']=='preflight' and s['reason']=='ADB device unauthorized/offline','unexpected offline dispatch or earlier failure: '+repr((calls,s,res.stdout)))
  print('PASS: actual Venus entry + reviewed host-only companion scripts over intact R13; deliberate offline preflight stops before any hardware command.')
  # No USB: deliberately invalid serial must be rejected before enumerating ADB.
  res=subprocess.run([sys.executable,'-B',str(d/'Check-Airbrush-Evidence.py'),'--serial','invalid /value'],env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,timeout=15)
  require(res.returncode==2 and 'invalid serial' in res.stdout and log.read_text().splitlines()==calls,'Airbrush negative test')
  print('PASS: actual Airbrush entry, wrong serial rejected; no device access.')
if __name__=='__main__':
 p=argparse.ArgumentParser()
 for n in ('base','venus','airbrush','pwsh'):p.add_argument(n,type=Path)
 run(p.parse_args())
