#!/usr/bin/env python3
"""Extract exact checked methods and existing push into an isolated host mock."""
from pathlib import Path
import os,re,subprocess,tempfile
P=Path(__file__).resolve().parent
s=(P/'work/src/libcamera/delayed_controls.cpp').read_text()
def method(n):
 m=re.search(r'^(?:bool|std::optional<ControlList>) DelayedControls::'+n+r'\(.*?^\}',s,re.M|re.S)
 assert m,n
 return m.group()
p=(P/'fixture.cpp').read_text().replace('/* ACTUAL_METHODS */','\n\n'.join(method(x) for x in ('push','pushChecked','getChecked','applyControlsChecked')))
with tempfile.TemporaryDirectory(prefix='flame-agc-fixture-') as d:
 f=Path(d)/'f.cpp';out=Path(d)/'f'
 f.write_text(p)
 subprocess.run(['c++','-std=c++17','-Wall','-Wextra','-Werror','-O1','-g',
  '-fsanitize=address,undefined','-fno-omit-frame-pointer','-I'+str(P/'work/include'),
  str(f),'-o',str(out)],check=True)
 subprocess.run([str(out)],check=True,timeout=15)
