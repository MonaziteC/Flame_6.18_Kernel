#!/usr/bin/env python3
"""Replay source-only F5 in a fresh destination. Never writes device/vendor image."""
from pathlib import Path as P
import argparse,hashlib,json,shutil,subprocess as sp
p=argparse.ArgumentParser();p.add_argument('mode',choices=['hal','boot']);p.add_argument('source',type=P,help='F4 CAF tree (hal) or authorized exact F4 android.hardware.audio.service.rc file (boot)');p.add_argument('destination',type=P);p.add_argument('--minimal-audit',action='store_true',help='HAL only, patch paths without build tree');a=p.parse_args()
here=P(__file__).resolve().parent;s=a.source.resolve();o=a.destination.resolve();m=json.loads((here/'source-manifest.json').read_text())
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else None
if o==s or s in o.parents or o in s.parents or o.exists():raise SystemExit('choose a new independent destination')
for n,d in m['archive_files_sha256'].items():
 if sha(here/n)!=d:raise SystemExit('archive source hash mismatch: '+n)
if a.mode=='hal':
 rows=m['hal_files_before_after'];f=here/'source/r23-f5-hal-boot-recovery.patch'
 for n,old,_ in rows:
  if sha(s/n)!=old:raise SystemExit('not exact F4 native CAF: '+n)
 if a.minimal_audit:
  o.mkdir(parents=True)
  for n,old,_ in rows:
   if old:(o/n).parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(s/n,o/n)
 else:sp.run(['cp','-a','--reflink=auto',str(s),str(o)],check=True)
else:
 if a.minimal_audit:raise SystemExit('--minimal-audit is HAL only')
 rows=m['boot_files_before_after'];f=here/'source/f5-boot-review.patch';base=here.parent/'r23-f4/source'
 source_for=lambda n:s if n=='android.hardware.audio.service.rc' else base/n
 for n,old,_ in rows:
  if old and sha(source_for(n))!=old:raise SystemExit('not exact F4 boot source: '+n)
 o.mkdir(parents=True)
 for n,old,_ in rows:
  if old:shutil.copyfile(source_for(n),o/n)
sp.run(['git','apply','--check',str(f)],cwd=o,check=True);sp.run(['git','apply',str(f)],cwd=o,check=True)
for n,old,want in rows:
 if sha(o/n)!=want:raise SystemExit('output hash mismatch: '+n)
 if old and sha((s/n) if a.mode=='hal' else source_for(n))!=old:raise SystemExit('original source unexpectedly changed: '+n)
print(f'PASS exact F5 {a.mode} replay: {len(rows)} output hashes, original source untouched.')
