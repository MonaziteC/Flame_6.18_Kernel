#!/usr/bin/env python3
from pathlib import Path
import json, shlex, subprocess, os
h=Path(__file__).resolve().parent
b=Path(os.environ['FLAME_LIBCAMERA_BUILD'])
src=Path(os.environ['FLAME_LIBCAMERA_SOURCE'])
out=Path(os.environ['FLAME_AGC_OUT'])
out.mkdir(parents=True,exist_ok=True)
db=json.loads((b/'compile_commands.json').read_text())
for f in ('src/libcamera/delayed_controls.cpp','src/libcamera/v4l2_device.cpp',
          'src/libcamera/pipeline/simple/simple.cpp'):
 a=[x for x in db if x['file'].endswith('/'+f)]
 assert len(a)==1,(f,len(a))
 x=a[0];cmd=shlex.split(x['command'])
 name=Path(f).name
 for k in ('-o','-MQ'):cmd[cmd.index(k)+1]=str(out/(name+'.o'))
 cmd[cmd.index('-MF')+1]=str(out/(name+'.d'))
 cmd[cmd.index('-c')+1]=str(h/'work'/f)
 cmd[1:1]=['-I'+str(h/'work/include'),'-I'+str(src/Path(f).parent)]
 with (out/(name+'.log')).open('w') as log:
  r=subprocess.run(cmd,cwd=x['directory'],stdout=log,stderr=subprocess.STDOUT)
 print(name,r.returncode)
 if r.returncode:print((out/(name+'.log')).read_text());raise SystemExit(r.returncode)
