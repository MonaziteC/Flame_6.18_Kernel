#!/usr/bin/env python3
"""Apply the ordered kernel patches to an independently recovered R22g tree.
No download, branches, checkout, reset, package, publisher or device command.
The input is verified before/after; any error leaves the unique work copy.
"""
from pathlib import Path as P
import argparse,subprocess as sp,tempfile,json,hashlib,shutil
p=argparse.ArgumentParser();p.add_argument('source',type=P);p.add_argument('destination',type=P,help='new, empty workspace destination; never modifies the source');p.add_argument('--minimal-audit',action='store_true',help='copy only the manifest input files for patch reproducibility; not buildable');ar=p.parse_args()
here=P(__file__).resolve().parent; man=json.loads((here/'source-manifest.json').read_text());s=ar.source.resolve();o=ar.destination.resolve()
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
if o==s or s in o.parents or o in s.parents or o.exists():raise SystemExit('choose a new independent scratch location')
rows=man['kernel-file-hashes-before-r22g-after-candidate']
for n,expect,_ in rows:
 if sha(s/n)!=expect:raise SystemExit(f'original R22g SHA mismatch: {n}')
if not ar.minimal_audit:
 # Copy-on-write or distinct data files only; no source aliasing if edits need a fallback.
 sp.run(['cp','-a','--reflink=auto',str(s),str(o)],check=True)
else:
 o.mkdir(parents=True)
 for n,_,_ in rows:
  (o/n).parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(s/n,o/n)
for n,sig in man['kernel-ordered-patches']:
 f=here/'source'/n
 if sha(f)!=sig:raise SystemExit(f'patch hash mismatch: {n}')
 sp.run(['git','apply','--check',str(f)],cwd=o,check=True)
 sp.run(['git','apply',str(f)],cwd=o,check=True)
for n,old,want in rows:
 if sha(o/n)!=want or sha(s/n)!=old:raise SystemExit(f'final SHA mismatch or original modified: {n}')
print(f'PASS {len(man["kernel-ordered-patches"])} ordered kernel patches and all {len(rows)} original/final SHA matches. Source unchanged.')
