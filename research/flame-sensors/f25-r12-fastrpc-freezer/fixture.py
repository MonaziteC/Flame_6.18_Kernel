#!/usr/bin/env python3
"""Extract actual reviewed functions; exercise selectors, not a simulated DSP."""
import re,subprocess,tempfile,os
from pathlib import Path
P=Path(__file__).resolve().parent
s=(P/'work/drivers/misc/fastrpc.c').read_text()
names=('fastrpc_flame_sdsp_listener','fastrpc_flame_reverse_listener','fastrpc_wait_invoke')
funcs=[]
for n in names:
 m=re.search(r'^static (?:bool|int) '+n+r'\([^;]*?\)\n\{.*?^\}',s,re.M|re.S)
 assert m,n;funcs.append(m.group())
c=(P/'fixture.c').read_text().replace('/* PROD */','\n\n'.join(funcs))
with tempfile.TemporaryDirectory() as d:
 p=Path(d)/'f.c';e=Path(d)/'fixture';p.write_text(c)
 subprocess.run(['cc','-std=gnu11','-Wall','-Wextra','-Werror','-fsanitize=address,undefined','-g',str(p),'-o',str(e)],check=True)
 subprocess.run([str(e)],check=True,env={**os.environ,'ASAN_OPTIONS':'detect_leaks=0'},timeout=15)
