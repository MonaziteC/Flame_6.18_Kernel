#!/usr/bin/env python3
"""Strict neverallow differential and offline effective policy AV checks.
Never use the -N databases in an image, as they serve offline analysis only."""
import ctypes as C, re, sys
from collections import Counter
from pathlib import Path
T=Path(__file__).resolve().parent/'test'
def assertions(p):
 s=p.read_text()
 assert 'Failed to build policydb' in s,p
 blocks=re.split(r'^neverallowx? check failed at ',s,flags=re.M)[1:]
 pairs=Counter()
 for b in blocks:
  keys=re.findall(r'^  (\(neverallowx? .+)$',b,re.M)
  assert len(keys)==1,b[:300]
  allows=re.findall(r'^(?:      (\(allow.+)|  (allow .+;))$',b,re.M)
  assert allows,b[:300]
  for a,j in allows:pairs[keys[0],a or j]+=1
 return len(blocks),pairs
name='combined' if sys.argv[1:]==['--combined'] else 'candidate'
base=assertions(T/'original.log');cand=assertions(T/(name+'.log'))
assert base==cand,('NEW NEVERALLOW',cand[1]-base[1])
print(f'STRICT unchanged: {base[0]} assertions / {sum(base[1].values())} pairs; existing baseline failure retained, NOT deployment green')
lib=Path('/tmp/f25-upstream-selinux/libsepol/src/libsepol.so.2')
L=C.CDLL(str(lib));libc=C.CDLL(None);libc.fopen.argtypes=[C.c_char_p,C.c_char_p];libc.fopen.restype=C.c_void_p;libc.fclose.argtypes=[C.c_void_p]
L.sepol_set_policydb_from_file.argtypes=[C.c_void_p]
L.sepol_context_to_sid.argtypes=[C.c_char_p,C.c_size_t,C.POINTER(C.c_uint32)]
L.sepol_string_to_security_class.argtypes=[C.c_char_p,C.POINTER(C.c_uint16)]
L.sepol_string_to_av_perm.argtypes=[C.c_uint16,C.c_char_p,C.POINTER(C.c_uint32)]
L.sepol_compute_av.argtypes=[C.c_uint32,C.c_uint32,C.c_uint16,C.c_uint32,C.POINTER(C.c_uint32)]
def load(p):
 f=libc.fopen(str(p).encode(),b'rb');assert f;assert L.sepol_set_policydb_from_file(f)==0;libc.fclose(f)
def sid(s):
 s=s.encode();x=C.c_uint32();assert L.sepol_context_to_sid(s,len(s),C.byref(x))==0,s;return x
n=0
def av(src,dst,cl,perm,expect):
 global n;n+=1
 a=sid('u:r:'+src+':s0');b=sid('u:object_r:'+dst+':s0')
 k=C.c_uint16();m=C.c_uint32();d=(C.c_uint32*5)()
 assert not L.sepol_string_to_security_class(cl.encode(),C.byref(k))
 assert not L.sepol_string_to_av_perm(k,perm.encode(),C.byref(m))
 assert not L.sepol_compute_av(a,b,k,m,d)
 got=bool(d[0]&m.value);assert got==expect,(src,dst,cl,perm,got,expect)
HAL='hal_sensors_default';GATE='vendor_flame_ssc_gate';SEED='vendor_flame_sensor_seed';DIR='vendor_flame_sensor_catalog_dir';FILE='vendor_flame_sensor_catalog_file'
for k in ('original',name):
 load(T/(k+'.audit-only.bin'))
 for p in ('create','write','append','unlink','rename','setattr','relabelfrom','relabelto'):
  av(HAL,'sensors_persist_file','file',p,False)
  av(GATE,'sensors_persist_file','file',p,False)
 for p in ('create','write','add_name','remove_name'):
  av(HAL,'sensors_persist_file','dir',p,False)
  av(GATE,'sensors_persist_file','dir',p,False)
 if k=='original':continue
 for p in ('search','getattr','write','add_name','remove_name'):av(HAL,DIR,'dir',p,True)
 for p in ('create','getattr','read','open','write','append','unlink'):av(HAL,FILE,'file',p,True)
 for p in ('create','write','unlink','rename','setattr','relabelfrom','relabelto'):av(GATE,FILE,'file',p,False)
 for p in ('getattr','read','open'):av(GATE,FILE,'file',p,True)
 for p in ('getattr','search','read','open'):av(GATE,DIR,'dir',p,True)
 for p in ('create','write','add_name','remove_name','relabelto'):av(GATE,DIR,'dir',p,False)
 for p in ('create','write','append','unlink','rename'):av(SEED,FILE,'file',p,False)
 # Unmatched filename inherits DIR type, HAL may not create a FILE of that type.
 av(HAL,DIR,'file','create',False);av(HAL,DIR,'file','write',False)
 for p in ('create','write','append','unlink'):
  av('hal_audio_default',FILE,'file',p,False)
  av('hal_camera_default',FILE,'file',p,False)
 for p in ('create','search','getattr','setattr','relabelto'):av('vendor_init',DIR,'dir',p,True)
 av(GATE,'mnt_vendor_file','dir','search',True)
print(f'{n} effective policy AV checks PASS; no HAL/gate physical persist mutation or unrelated HAL catalog writing')
