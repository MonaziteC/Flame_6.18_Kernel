#!/usr/bin/env python3
"""Replay pinned public source patches to a separate R21 native CAF copy.
No network, proprietary files, binary generation, publication or device action.
"""
from pathlib import Path as P
import argparse,subprocess as sp,json,hashlib,shutil
p=argparse.ArgumentParser();p.add_argument('source',type=P);p.add_argument('destination',type=P);p.add_argument('--minimal-audit',action='store_true',help='copy only pinned patch files; not a build tree');a=p.parse_args()
here=P(__file__).resolve().parent;s=a.source.resolve();o=a.destination.resolve()
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else None
if o==s or s in o.parents or o in s.parents or o.exists():raise SystemExit('choose a new independent destination')
m=json.loads((here/'source-manifest.json').read_text());rows=json.loads((here/'HAL-SOURCE-REPLAY.json').read_text())['files_before_after_sha256']
for n,expect,_ in rows:
 if sha(s/n)!=expect:raise SystemExit(f'original R21 native CAF hash mismatch: {n}')
if a.minimal_audit:
 o.mkdir(parents=True)
 for n,old,_ in rows:
  if old:
   (o/n).parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(s/n,o/n)
else:
 sp.run(['cp','-a','--reflink=auto',str(s),str(o)],check=True)
for n,digest in m['HAL-patches']:
 f=here/'source'/n
 if sha(f)!=digest:raise SystemExit(f'patch hash mismatch: {n}')
 sp.run(['git','apply','--check',str(f)],cwd=o,check=True)
 sp.run(['git','apply',str(f)],cwd=o,check=True)
for n,old,want in rows:
 if sha(o/n)!=want or sha(s/n)!=old:raise SystemExit(f'final hash mismatch or original changed: {n}')
print(f'PASS {len(m["HAL-patches"])} ordered HAL patches and {len(rows)} exact output hashes. Original source untouched.')
