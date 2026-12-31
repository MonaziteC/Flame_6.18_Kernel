#!/usr/bin/env python3
import sys, hashlib
from pathlib import Path
r=Path(sys.argv[1])
def syms(p):
 rows={}
 for l in p.read_text().splitlines():
  c,x,o,group,*ns=l.split()
  if o!='vmlinux':continue
  if x in rows: raise ValueError(f'duplicate: {x}')
  rows[x]=(c,group,tuple(ns))
 return rows
old=syms(r/'repo/research/flame-audio/r23-f25/build/vmlinux.symvers');new=syms(r/'out/Module.symvers')
d=sorted(x for x in old.keys()|new.keys() if old.get(x)!=new.get(x))
print(f'original published symbol count={len(old)} new linked={len(new)} changes={len(d)}')
for x in d[:12]:print('DIFF',x,old.get(x),new.get(x))
if len(old)!=18870 or d:raise ValueError('export ABI drift or incomplete original')
