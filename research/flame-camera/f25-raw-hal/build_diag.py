#!/usr/bin/env python3
"""Compile all Camera3 HAL TUs for diagnostic class-layout consistency, using existing exact Meson target commands; never mutate the production build."""
from pathlib import Path as P
import subprocess,shlex,sys,concurrent.futures,os,re
B=P(sys.argv[1]).resolve();new=P(sys.argv[2]).resolve();out=P(sys.argv[3]).resolve();ninja=P(sys.argv[4]).resolve();out.mkdir()
cmds=[shlex.split(x) for x in subprocess.check_output([ninja,'-t','commands','src/android/libcamera-hal.so'],cwd=B,text=True).splitlines()];prefix='src/android/libcamera-hal.so.p/'
link=cmds[-1];objs={x for x in link if x.startswith(prefix) and x.endswith('.o')};assert len(objs)==19
jobs={}
for cmd in cmds:
 if '-o' not in cmd or '-c' not in cmd:continue
 obj=cmd[cmd.index('-o')+1]
 if obj not in objs:continue
 original=(B/cmd[cmd.index('-c')+1]).resolve();rel=original.relative_to(B.parent/'src/libcamera-r9');source=new/rel;assert source.is_file(),source
 target=out/P(obj).name
 for k in ('-o','-MQ'):cmd[cmd.index(k)+1]=str(target)
 cmd[cmd.index('-MF')+1]=str(target)+'.d';cmd[cmd.index('-c')+1]=str(source)
 cmd[1:1]=['-DFLAME_RAW_DIAGNOSTIC=1','-Werror']
 jobs[obj]=(cmd,target)
assert len(jobs)==len(objs)
def run(kv):
 obj,(cmd,p)=kv;r=subprocess.run(cmd,cwd=B,capture_output=True,text=True);(out/(p.name+'.log')).write_text(r.stdout+r.stderr);return obj,r.returncode,r.stdout+r.stderr
with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
 results=list(pool.map(run,jobs.items()))
for n,rc,log in results:print(n,rc,log,flush=True)
assert not any(rc for _,rc,_ in results)
link=[str(jobs[x][1]) if x in jobs else x for x in link];target=out/'camera.msmnile.so';link[link.index('-o')+1]=str(target);link=[x for x in link if not x.startswith('-Wl,-rpath,')]
subprocess.run(link,cwd=B,check=True)
assert not re.search(r'\((?:RUNPATH|RPATH)\)',subprocess.check_output(['readelf','-d',str(target)],text=True))
print('diagnostic all HAL objects+link passed',target)
