#!/usr/bin/env python3
import sys,re,subprocess as sp,hashlib,json
from pathlib import Path as P
old,new,ndk=map(P,sys.argv[1:]); ndk=ndk/'toolchains/llvm/prebuilt/linux-x86_64/bin'
def get(t,args):
 return sp.check_output([ndk/t,*args],text=True)
def audit(f):
 sy=get('llvm-readelf',['--dyn-syms','-W',f]); syms=[x.split() for x in sy.splitlines()if ' GLOBAL ' in x or ' WEAK ' in x]; sets=[{(x[7],x[3],x[4],x[5]) for x in syms if (x[6]=='UND')==und} for und in [False,True]]
 d=get('llvm-readelf',['-W','-d','-l','-h',f])
 assert 'AArch64' in d and 'GNU_RELRO' in d and ('BIND_NOW' in d or ' NOW' in d) and not re.search(r'GNU_STACK[^\n]*RWE|\((?:RPATH|RUNPATH|TEXTREL)\)',d)
 return tuple(sets+[re.findall(r'\(NEEDED\).*?\[([^\]]+)\]',d)])
sha=lambda b:hashlib.sha256(b).hexdigest()
for n in ['libflame_chre_sdsp.so','flame_sscrpcd']:
 a,b=old/n,new/n
 ae,ai,ad=audit(a);be,bi,bd=audit(b)
 assert ad==bd,(ad,bd)
 if n.startswith('lib'):
  assert not ae-be and be-ae=={('flame_io_snapshot','FUNC','GLOBAL','DEFAULT')},(ae-be,be-ae)
  assert ai==bi,(ai-bi,bi-ai)
  dis=get('llvm-objdump',['-d','--disassemble-symbols=fastrpc_discover_domains',b])
  assert re.search(r'\bmov\s+w0, wzr|\bmov\s+w0, #0x?0',dis) and re.search(r'\bret\b',dis) and not re.search(r'\bbl\s+',dis),dis
  print('Optional discover_domains returns empty without calling opendir, watcher or any syscall; no invented domain. DSO original imports/exports preserve version/type/bind/visibility; sole additive exported symbol flame_io_snapshot.')
 else:
  norm=lambda v:{x[0].split('@')[0] for x in v}
  assert ae==be and norm(ai)<=norm(bi) and norm(bi)-norm(ai)=={'flame_io_snapshot'},(norm(ai)-norm(bi),norm(bi)-norm(ai))
  assert '[Requesting program interpreter: /system/bin/linker64]' in get('llvm-readelf',['-l',b])
  print('Listener preserves every import name, adds only flame_io_snapshot; system Bionic imports now carry NDK LIBC version.')
 print(n,'exports',len(ae),len(be),'imports',len(ai),len(bi),'NEEDED',ad,'R5-bytes',len(a.read_bytes()),'R5',sha(a.read_bytes()),'R6-bytes',len(b.read_bytes()),'R6',sha(b.read_bytes()),'zero-padded-to-R5',sha(b.read_bytes().ljust(a.stat().st_size,b'\0')))
