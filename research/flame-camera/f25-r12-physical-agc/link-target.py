#!/usr/bin/env python3
from pathlib import Path
import os,subprocess,shlex,re,hashlib
from mesonbuild.scripts.depfixer import fix_rpath
h=Path(__file__).resolve().parent
b=Path(os.environ['FLAME_LIBCAMERA_BUILD'])
ninja=os.environ['FLAME_NINJA']
obj=Path(os.environ['FLAME_AGC_OUT'])
o=Path(os.environ['FLAME_AGC_LINK'])
old=Path(os.environ['FLAME_OLD_LIBCAMERA'])
o.mkdir(parents=True,exist_ok=True)
cmd=shlex.split(subprocess.check_output([ninja,'-t','commands','src/libcamera/libcamera.so'],cwd=b,text=True).splitlines()[-1])
pinned={
 'delayed_controls.cpp.o':('2951092d680d5d400c0be39510ae58bee4c4a547479d0e1b8aa229d9b17d26ef','delayed_controls.cpp.o'),
 'pipeline_simple_simple.cpp.o':('8773a30f1614905cf7b89687ceed0204218cea86869a23686adecbc8e97e2bc1','simple.cpp.o'),
 'v4l2_device.cpp.o':('6e5df8f6fb115e15b2bf8a7e8ffc54e287efc12e06ae71090177e0ec5a323eaa','v4l2_device.cpp.o')}
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
assert sha(old)=='78a3875103361d03bf6ae0d3d89846a609d350c7d658703f17b2148ce14392b0'
def release(c,dest):
 c=c[:];c[c.index('-o')+1]=str(dest)
 subprocess.run(c,cwd=b,check=True)
 def entries():return re.findall(r'\((?:RUNPATH|RPATH)\).*?\[([^\]]*)\]',subprocess.check_output(['readelf','-d',str(dest)],text=True))
 if entries():fix_rpath(str(dest),{s.encode() for e in entries() for s in e.split(':')},'','',{},False)
 assert not entries(),dest
 strip=Path(c[0]).parent/'llvm-strip'
 subprocess.run([str(strip),'--strip-unneeded',str(dest)],check=True)
 return sha(dest)
base=o/'baseline-relinked.so'
oldhash=release(cmd,base)
print('baseline exact',oldhash)
if oldhash!=sha(old):raise SystemExit("original R9 release link not reproducible; do not claim exact source")
used=set()
for i,t in enumerate(cmd):
 n=Path(t).name
 if n in pinned:
  dig,name=pinned[n];p=obj/name
  assert sha(p)==dig,p
  cmd[i]=str(p);used.add(n)
assert used==pinned.keys(),used
new=o/'libcamera.so'
print('candidate',release(cmd,new),new.stat().st_size)
