#!/usr/bin/env python3
from pathlib import Path
import subprocess, shlex, os, shutil
h=Path(__file__).resolve().parent
a=Path(os.environ['FLAME_ACK_WORKSPACE'])
o=Path(os.environ['FLAME_ACK_OUT'])
k=a/'ack'
out=Path(os.environ['FLAME_CAMERA_OUT'])
out.mkdir(parents=True,exist_ok=True)
p=Path(os.environ['FLAME_CAMSS_BASE'])
sub=Path('drivers/media/platform/qcom/camss')
# Build in a fresh complete overlay: sibling includes must resolve to the
# same candidate headers, never original CAMSS source by accident.
stage=out/'source'
if stage.exists():
 raise SystemExit("use fresh FLAME_CAMERA_OUT (no stale header tree)")
shutil.copytree(p,stage)
for f in (h/'work'/sub).iterdir():
 shutil.copy2(f,stage/f.name)
for name in ('camss-csid','camss-csid-gen2','camss-vfe-17x'):
 f=o/sub/('.'+name+'.o.cmd')
 cmd=shlex.split(f.read_text().splitlines()[0].split(':=',1)[1].strip())
 for i,t in enumerate(cmd):
  if t.startswith('-Wp,-MMD,'):cmd[i]='-Wp,-MMD,'+str(out/(name+'.d'))
  if t==str(sub/(name+'.o')):cmd[i]=str(out/(name+'.o'))
  if t==str(k/sub/(name+'.c')):cmd[i]=str(stage/(name+'.c'))
 cmd[1:1]=['-I'+str(stage)]
 with (out/(name+'-build.log')).open('w') as log:
  r=subprocess.run(cmd,cwd=o,stdout=log,stderr=subprocess.STDOUT)
  print(name,r.returncode)
  if r.returncode:print((out/(name+'-build.log')).read_text());raise SystemExit(1)
