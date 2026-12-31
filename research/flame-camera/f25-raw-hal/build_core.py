#!/usr/bin/env python3
from pathlib import Path as P
import sys,subprocess,shlex,os,concurrent.futures
H=P(__file__).resolve().parent
cache=H.parent/'f25-agent5'
src=H.parent/'f25-r6-agent5/libcamera-0.5.2'
overlay=H/'core-overlay'
ninja=H.parent/'toolcache/pytools/bin/ninja'
mode=sys.argv[1] if len(sys.argv)>1 else 'android'; assert mode in ('android','host'); b=cache/mode
paths=['src/libcamera/software_isp/debayer_cpu.cpp','src/libcamera/software_isp/software_isp.cpp','src/libcamera/pipeline/simple/simple.cpp']
def run(p):
 name=p.split('src/libcamera/')[-1].replace('/','_')+'.o'
 target='src/libcamera/libcamera.so'+('.0.5.2' if mode=='host' else '')+'.p/'+name
 cmd=shlex.split(subprocess.check_output([ninja,'-t','commands',target],cwd=b,text=True).splitlines()[-1])
 out=H/(('host-' if mode=='host' else '')+name)
 for k in ('-o','-MQ'):cmd[cmd.index(k)+1]=str(out)
 cmd[cmd.index('-MF')+1]=str(out)+'.d'
 cmd[cmd.index('-c')+1]=str(overlay/p)
 cmd[1:1]=['-I'+str(overlay/'include'),'-I'+str(src/P(p).parent)]
 result=subprocess.run(cmd,cwd=b,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True)
 return name,result.returncode,result.stdout
with concurrent.futures.ThreadPoolExecutor(max_workers=3) as e:
 results=list(e.map(run,paths))
for n,rc,log in results:print(n,rc,log)
if any(x[1] for x in results):sys.exit(1)
