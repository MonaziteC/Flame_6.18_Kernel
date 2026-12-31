#!/usr/bin/env python3
"""Streaming exact comparison. Fake input is generated locally, never use real imagery."""
import subprocess,hashlib
from contextlib import ExitStack
with ExitStack() as s:
 ps=[s.enter_context(subprocess.Popen(['./'+v],stderr=s.enter_context(open(v+'.measure','wb')),stdout=subprocess.PIPE)) for v in ('r2','r6')]
 size=0; dig=hashlib.sha256()
 while True:
  a,b=(p.stdout.read(131072) for p in ps)
  if a!=b: raise SystemExit('different near offset '+str(size))
  if not a:break
  size+=len(a); dig.update(a)
 assert all(x.wait()==0 for x in ps)
 print('40 frames, including per-plane data, row padding and ISP histogram/color sums')
 print('Compared bytes',size,'SHA256',dig.hexdigest())
