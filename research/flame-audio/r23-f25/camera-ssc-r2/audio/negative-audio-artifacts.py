#!/usr/bin/env python3
"""Mutation controls for an offline DTB only. Never writes to a live device."""
import argparse, hashlib, runpy, struct, subprocess, sys, tempfile
from pathlib import Path
ap=argparse.ArgumentParser();ap.add_argument('candidate',type=Path);o=ap.parse_args()
here=Path(__file__).resolve().parent; gate=here/'verify-f25-audio-graph.py'
orig=o.candidate.read_bytes();u=lambda off:struct.unpack_from('>I',orig,off)[0];off=u(8);end=off+u(36);strings=orig[u(12):u(12)+u(32)];roots=[];positions={}
while off<end:
    tok=off;k=u(off);off+=4
    if k==1:
        z=orig.index(0,off,end);roots.append(orig[off:z].decode());off=(z+4)&~3
    elif k==2:roots.pop()
    elif k==3:
        num,idx=struct.unpack_from('>II',orig,off);off+=8
        key=strings[idx:strings.index(0,idx)].decode()
        positions['/'.join(roots) or '/',key]=(tok,off,num);off=(off+num+3)&~3
    elif k not in (4,9):raise RuntimeError("invalid FDT")
    elif k==9:break
amp='/soc@0/geniqup@cc0000/i2c@c94000/speaker-amp@'
codec='/sound/speaker-dai-link/codec'
feedback='/soc@0/remoteproc@17300000/glink-edge/apr/service@4/dais/dai@39'
def pack(*val):return struct.pack('>'+'I'*len(val),*val)
cases=[
 ('old voltage',amp+'40','cirrus,boost-ctl-millivolt',lambda b:pack(4500)),
 ('old current',amp+'41','cirrus,boost-peak-milliamp',lambda b:pack(1600)),
 ('temperature warning wrong',amp+'40','cirrus,temp-warn-threshold',lambda b:pack(0)),
 ('missing protection',amp+'41','cirrus,safe-volume-clamp',None),
 ('stereo codec order swapped',codec,'sound-dai',lambda b:b[4:]+b[:4]),
 ('feedback dai aliases RX',feedback,'reg',lambda b:pack(0x38)),
 ('calibration SID changed','/audio-calibration','iommus',lambda b:b[:4]+pack(0x1801)+b[8:]),
]
def call(path):
 return subprocess.run([sys.executable,str(gate),str(here/'original.dtb'),str(path),'--f15-lower-bound'],capture_output=True,text=True)
g=call(o.candidate)
if g.returncode:raise SystemExit('REFUSED: real candidate did not pass (not a valid negative control)\n'+g.stdout+g.stderr)
print('positive-control=PASS',hashlib.sha256(orig).hexdigest())
with tempfile.TemporaryDirectory() as tmp:
 dest=Path(tmp)/'mutation.dtb'
 for label,p,k,func in cases:
  b=bytearray(orig);s,d,n=positions[p,k]
  if func is None:b[s:(d+n+3)&~3]=pack(4)*(((d+n+3)&~3)-s>>2)
  else:
   delta=func(orig[d:d+n]);assert len(delta)==n and delta!=orig[d:d+n];b[d:d+n]=delta
  assert len(b)==len(orig);dest.write_bytes(b);r=call(dest)
  if r.returncode!=1 or p not in r.stdout or k not in r.stdout or r.stderr:
   raise SystemExit('MUTATION WAS NOT SEMANTICALLY REJECTED: '+label+'\n'+r.stdout+r.stderr)
  print(label,'REJECTED',p,k)
