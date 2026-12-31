#!/usr/bin/env python3
from pathlib import Path as P
import subprocess as S,re,sys
ndk,lib,daemon,vendor=map(lambda p:P(p).resolve(),sys.argv[1:])
def readelf(p,*flags):return S.check_output(['readelf',*flags,str(p)],text=True)
def symbols(p,imports):
 s=readelf(p,'--dyn-syms','-W');a={}
 for l in s.splitlines():
  t=l.split()
  if len(t)<8 or not t[0].endswith(':') or t[4] not in ('GLOBAL','WEAK'):continue
  if (t[6]=='UND')==imports:a[t[7].replace('@@','@')]=(t[3],t[4])
 return a
def deps(p):return re.findall(r'\(NEEDED\).*?\[([^\]]+)\]',readelf(p,'-dW'))
assert deps(lib)==['libdl.so','liblog.so','libm.so','libc.so']
expect={'remote_handle_open','remote_handle_invoke','remote_handle_close'}
assert set(symbols(lib,False))==expect
assert 'libflmchre.so' in deps(daemon) and 'libsdsprpc.so' not in deps(daemon)
for e in expect:assert symbols(daemon,True)[e]==('FUNC','GLOBAL')
a=symbols(lib,True);sy={}
for n in deps(lib):
 p=ndk/'toolchains/llvm/prebuilt/linux-x86_64/sysroot/usr/lib/aarch64-linux-android/34'/n
 sy.update(symbols(p,False))
missing={n:v for n,v in a.items() if n not in sy}
diff={n:(v,sy[n]) for n,v in a.items() if n in sy and v[0]!=sy[n][0]}
assert not missing and not diff,(missing,diff)
allinfo=readelf(lib,'-hW','-lW','-dW')
for v in ['AArch64','GNU_RELRO','BIND_NOW','libflmchre.so']:assert v in allinfo
assert not re.search(r'GNU_STACK[^\n]*RWE|\((RPATH|RUNPATH|TEXTREL)\)',allinfo)
print('CHRE DSO 3 exports; NDK API34 imports',len(a),'strong',sum(v[1]=='GLOBAL' for v in a.values()),'weak',sum(v[1]=='WEAK' for v in a.values()),'zero missing/type diffs; RELRO/NX/NOW')
seen=set();missing=set();old=[]
def walk(p):
 for name in deps(p):
  if name in seen:continue
  seen.add(name)
  if name=='libsdsprpc.so':old.append(str(p))
  if (vendor/'lib64'/name).is_file():walk(vendor/'lib64'/name)
  elif name!='libflmchre.so':missing.add(name)
walk(daemon)
assert not old,old
print('Actual vendor available transitive dependency graph contains no libsdsprpc.so; unresolved platform/other provider names:',','.join(sorted(missing)))
