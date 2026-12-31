"""Audit the actual R5 image exports/imports against a candidate, not object files."""
import argparse, hashlib, json, re, subprocess
from pathlib import Path
a=argparse.ArgumentParser()
a.add_argument('original',type=Path);a.add_argument('candidate',type=Path)
a.add_argument('consumers',type=Path,nargs='+');arg=a.parse_args()
def run(p,*o):
 return subprocess.check_output(['readelf','-W',*o,str(p)],text=True)
def h(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def sym(p):
 out={};imports=set()
 for raw in run(p,'--dyn-syms').splitlines():
  x=raw.split()
  if len(x)<8 or not x[0].endswith(':') or x[4] not in ('GLOBAL','WEAK'):continue
  if x[6]=='UND':imports.add(x[7])
  else:out[x[7]]=(x[3],x[4],x[5])
 return out,imports
def dep(p):
 out=run(p,'-d');return re.findall(r'\(NEEDED\).*?\[(.*?)\]',out),re.findall(r'\(SONAME\).*?\[(.*?)\]',out)
def versions(p):return re.findall(r'(?:File|Name): ([\w.]+)',run(p,'-V').split('Version needs section')[-1])
old,new=arg.original,arg.candidate
assert h(old)=='ec7c62f2d631e20e31075468a1a80e2206feba2fe281b14ccf2195dd6c8a6290'
assert h(new)=='5f7cf14967e26d25693355255f6cad9d0495e6befa9140c9c25a2654565d2e21'
e,u=sym(old);e1,u1=sym(new)
assert len(e1)==212 and e==e1
assert dep(old)==dep(new)==(['libc++.so','libc.so','libm.so','libdl.so'],['libdrm.so'])
assert versions(old)==versions(new)==['libc.so','LIBC']
newu=u1-u
assert newu=={'syslog@LIBC','__cxa_atexit@LIBC','__register_atfork@LIBC'}
consumers={}
for p in arg.consumers:
 names={x for x in sym(p)[1] if x.startswith('drm')}
 assert 'libdrm.so' in dep(p)[0] and names<=e1.keys() and {'drmGetDevice2','drmGetDevices2'}<=names
 consumers[p.name]=dict(sha256=h(p),resolved=sorted(names))
assert {k:len(v['resolved']) for k,v in consumers.items()}=={'libEGL_mesa.so':9,'libgallium_dri.so':18}
assert 'AArch64' in run(new,'-h') and 'BIND_NOW' in run(new,'-d')
print(json.dumps(dict(old=h(old),new=h(new),export_parity=len(e),needed=dep(new)[0],soname=dep(new)[1][0],import_versions=versions(new),extra_libc_imports=sorted(newu),consumers=consumers),indent=2))
