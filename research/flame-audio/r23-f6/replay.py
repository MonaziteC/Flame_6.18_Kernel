#!/usr/bin/env python3
"""Exact F5 -> F6 source-only replay into a new independent destination."""
import argparse,hashlib,json,shutil,subprocess
from pathlib import Path as P
p=argparse.ArgumentParser();p.add_argument('mode',choices=['hal','boot']);p.add_argument('source',type=P);p.add_argument('destination',type=P);p.add_argument('--minimal-audit',action='store_true');a=p.parse_args()
here=P(__file__).resolve().parent
s=a.source.resolve();o=a.destination.resolve()
m=json.loads((here/'source-manifest.json').read_text())
def sha(f):return hashlib.sha256(f.read_bytes()).hexdigest() if f.is_file() else None
if o.exists() or o==s or o in s.parents or s in o.parents:raise SystemExit('choose a new independent destination')
for n,h in m['archive_files_sha256'].items():
 if sha(here/n)!=h:raise SystemExit('archive source hash mismatch: '+n)
rows=m[a.mode+'_files_before_after']
for n,h,_ in rows:
 if sha(s/n)!=h:raise SystemExit('not exact F5 source: '+n)
if a.minimal_audit:
 o.mkdir(parents=True)
 for n,h,_ in rows:
  if h is not None:
   (o/n).parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(s/n,o/n)
else:subprocess.run(['cp','-a','--reflink=auto',str(s),str(o)],check=True)
patch=here/'source'/m[a.mode+'_patch']
subprocess.run(['git','apply','--check',str(patch)],cwd=o,check=True)
subprocess.run(['git','apply',str(patch)],cwd=o,check=True)
for n,h,y in rows:
 if sha(o/n)!=y or sha(s/n)!=h:raise SystemExit('output/source mismatch: '+n)
print('PASS exact F6 '+a.mode+' replay: '+str(len(rows))+' output hashes, F5 source unchanged')
