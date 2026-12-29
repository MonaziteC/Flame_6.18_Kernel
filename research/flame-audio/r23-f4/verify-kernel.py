#!/usr/bin/env python3
"""Verify all 108 R22g source identities and exactly the frozen F4 changes."""
from pathlib import Path as P
import argparse,json,hashlib
p=argparse.ArgumentParser();p.add_argument('tree',type=P);p.add_argument('--base',action='store_true');a=p.parse_args();h=P(__file__).resolve().parent
m=json.loads((h/'source-manifest.json').read_text());expected={}
for line in (h.parent/'r22g'/'R22g.sha256').read_text().splitlines():
 if line.strip():
  digest,n=line.split(None,1);expected[n.lstrip('*')]=digest
assert len(expected)==m['r22g-source-count']
for n,b,f in m['kernel-file-hashes-before-r22g-after-candidate']:
 if expected[n]!=b:raise SystemExit(f'base metadata mismatch: {n}')
 if not a.base:expected[n]=f
for n,want in expected.items():
 file=a.tree/n
 if not file.is_file() or hashlib.sha256(file.read_bytes()).hexdigest()!=want:raise SystemExit(f'source hash mismatch: {n}')
print('PASS all',len(expected),'exact','R22g input' if a.base else 'F4 final','tracked source identities')
