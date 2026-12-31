#!/usr/bin/env python3
"""Reuse a *verified* R2 cache, add one TU and link in a separate output directory.
The image's signed IPA and its public key in libcamera are never modified.
Env: CACHE (R2 workspace), NINJA, SRC (patched v0.5.2), NDK_BIN (LLVM)."""
import pathlib,sys,re,os,shlex,subprocess,hashlib
P=pathlib.Path
W=P.cwd()
cache=P(os.environ.get('CACHE',W.parent/'f25-agent5')).resolve()
src=P(os.environ.get('SRC',W/'libcamera-0.5.2')).resolve()
ninja=os.environ.get('NINJA',W.parent/'toolcache/pytools/bin/ninja')
ndk=P(os.environ.get('NDK_BIN',W.parent/'toolcache/android-ndk-r28c/toolchains/llvm/prebuilt/linux-x86_64/bin'))
assert cache!=W
if hashlib.sha256((cache/'artifact/libcamera.so').read_bytes()).hexdigest()!='8b9c4ab73876a80acac0042ae1151e18b62a45d0a695d385d6605f487efa768f':
 raise SystemExit('Not the pinned Flame R2 core')
for n in ['android','host']:
 b=cache/n; lib='src/libcamera/libcamera.so'+('.0.5.2' if n=='host' else '')
 obj=lib+'.p/software_isp_debayer_cpu.cpp.o'; x=W/(n+'-r6.o')
 def cmds(t):
  ls=subprocess.check_output([ninja,'-t','commands',t],cwd=b,text=True).splitlines()
  return shlex.split(ls[-1])
 cmd=cmds(obj)
 for arg in ('-o','-MQ'):cmd[cmd.index(arg)+1]=str(x)
 cmd[cmd.index('-MF')+1]=str(x)+'.d'
 cmd[cmd.index('-c')+1]=str(src/'src/libcamera/software_isp/debayer_cpu.cpp')
 subprocess.run(cmd,cwd=b,check=True)
 if n=='android':
  import site; site.addsitedir(str(cache/'py'))
  from mesonbuild.scripts.depfixer import fix_rpath
  def link(objfile, out):
   cmd=cmds(lib);assert cmd.count(obj)==1;cmd[cmd.index(obj)]=str(objfile)
   cmd[cmd.index('-o')+1]=str(out)
   subprocess.run(cmd,cwd=b,check=True)
   def rpaths():
    return re.findall(r'\((?:RUNPATH|RPATH)\).*?\[([^\]]*)\]',subprocess.check_output(['readelf','-d',out],text=True))
   fix_rpath(str(out),{r.encode() for p in rpaths() for r in p.split(':')},'','',{},False)
   assert not rpaths()
   subprocess.run([ndk/'llvm-strip','--strip-unneeded',out],check=True)
   return hashlib.sha256(out.read_bytes()).hexdigest()
  oldsum=link(obj, W/'cache-replay.so')
  if oldsum != '8b9c4ab73876a80acac0042ae1151e18b62a45d0a695d385d6605f487efa768f':
   raise SystemExit('R2 complete object/link replay differs from the real device baseline: '+oldsum)
  out=W/'libcamera.so'
  print('R2 cache replay',oldsum,'R6',link(x,out),out.stat().st_size,flush=True)
