#!/usr/bin/env python3
"""Strict baseline differential; offline merged AV query. Never load device policy."""
import ctypes as C,os,re,sys,zipfile,subprocess as S
from collections import Counter
from pathlib import Path as P
H=P(__file__).resolve().parent
sc,lib,z,v,out=map(lambda p:P(p).resolve(),sys.argv[1:])
out.mkdir(exist_ok=True)
env={**os.environ,'LD_LIBRARY_PATH':str(lib.parent)}
names=['system__etc__selinux__plat_sepolicy.cil','system__etc__selinux__mapping__202604.cil','system__etc__selinux__plat_sepolicy_genfs_202604.cil','system_ext__etc__selinux__mapping__202604.cil','system_ext__etc__selinux__system_ext_sepolicy.cil','product__etc__selinux__mapping__202604.cil','product__etc__selinux__product_sepolicy.cil','vendor__etc__selinux__plat_pub_versioned.cil']
with zipfile.ZipFile(z)as f:
 for n in names+['odm__etc__selinux__odm_sepolicy.cil']:(out/n).write_bytes(f.read(n))
inputs=[out/n for n in names]+[v,out/'odm__etc__selinux__odm_sepolicy.cil']
def strict(name,extra):
 if name=='baseline' and (out/'baseline.log').is_file():
  from types import SimpleNamespace
  r=SimpleNamespace(returncode=255,stdout=(out/'baseline.log').read_text())
 else:
  r=S.run([sc,'-m','-M','true','-G','-c','35','-o',out/(name+'.bin'),'-f','/dev/null',*inputs,*extra],env=env,stdout=S.PIPE,stderr=S.STDOUT,text=True)
  (out/(name+'.log')).write_text(r.stdout)
 blocks=re.split(r'^neverallowx? check failed at ',r.stdout,flags=re.M)[1:]
 pairs=Counter()
 for b in blocks:
  keys=re.findall(r'^  (\(neverallowx? .+)$',b,re.M);assert len(keys)==1,b[:300]
  allows=re.findall(r'^(?:      (\(allow.+)|  (allow .+;))$',b,re.M);assert allows,b[:300]
  for a,b in allows:pairs[keys[0],a or b]+=1
 if r.returncode and not blocks:raise RuntimeError(r.stdout[:1000])
 print(name,'strict rc',r.returncode,'assertions',len(blocks),'pairs',sum(pairs.values()))
 return r.returncode,pairs
base=strict('baseline',[])
from concurrent.futures import ThreadPoolExecutor
pool=ThreadPoolExecutor(max_workers=3)
future=pool.submit(strict,'candidate',[H/'policy.cil',H/'audit_policy.cil'])
# Offline-only AV compiles independent of strict check.
av_futures=[pool.submit(S.run,[sc,'-m','-M','true','-G','-N','-c','35','-o',out/(name+'-audit-only.bin'),'-f','/dev/null',*inputs,*ext],env=env,check=True) for name,ext in [('base',[]),('proposed',[H/'policy.cil',H/'audit_policy.cil'])]]
plan=future.result()
assert base==plan,('candidate new regression',plan[1]-base[1])
print('No additional strict neverallow/xperm violation; existing baseline strict failure remains and is not deployment green.')
# Android kernel policy currently compiled with historical exceptions. Use -N
# ONLY for a scratch offline AV database, NEVER for policy output to user/device.
for future in av_futures:future.result()
pool.shutdown()
L=C.CDLL(str(lib));libc=C.CDLL(None);libc.fopen.argtypes=[C.c_char_p,C.c_char_p];libc.fopen.restype=C.c_void_p;libc.fclose.argtypes=[C.c_void_p]
L.sepol_set_policydb_from_file.argtypes=[C.c_void_p]
L.sepol_context_to_sid.argtypes=[C.c_char_p,C.c_size_t,C.POINTER(C.c_uint32)]
L.sepol_string_to_security_class.argtypes=[C.c_char_p,C.POINTER(C.c_uint16)]
L.sepol_string_to_av_perm.argtypes=[C.c_uint16,C.c_char_p,C.POINTER(C.c_uint32)]
L.sepol_compute_av.argtypes=[C.c_uint32,C.c_uint32,C.c_uint16,C.c_uint32,C.POINTER(C.c_uint32)]
def load(path):
 f=libc.fopen(str(path).encode(),b'rb');assert f;assert L.sepol_set_policydb_from_file(f)==0;libc.fclose(f)
def sid(s):
 s=s.encode();x=C.c_uint32();assert L.sepol_context_to_sid(s,len(s),C.byref(x))==0,s;return x
def av(src,dst,cl,p):
 a=sid('u:r:'+src+':s0');b=sid('u:object_r:'+dst+':s0')
 k=C.c_uint16();m=C.c_uint32();d=(C.c_uint32*5)()
 assert not L.sepol_string_to_security_class(cl.encode(),C.byref(k))
 assert not L.sepol_string_to_av_perm(k,p.encode(),C.byref(m))
 assert not L.sepol_compute_av(a,b,k,m,d)
 return bool(d[0]&m.value)
for name,expect in [('base',False),('proposed',True)]:
 load(out/(name+'-audit-only.bin'))
 for perm in ['open','read','ioctl']:
  assert av('sensors','vendor_flame_sdsp_rpc_device','chr_file',perm)
  assert av('chre','vendor_flame_sdsp_rpc_device','chr_file',perm)==expect,(name,perm)
 for src in ['chre','sensors','hal_contexthub_default','hal_sensors_default']:
  assert not av(src,'vendor_flame_sdsp_rpc_device','chr_file','write')
  if src not in ['chre','sensors']:assert not av(src,'vendor_flame_sdsp_rpc_device','chr_file','open')
 for prop in ['vendor_flame_sensor_gate_prop','vendor_flame_ssc_ready_prop','vendor_flame_listener_reg_prop']:
  assert not av('chre',prop,'property_service','set')
  if expect:assert av('chre',prop,'file','read')
 for perm in ['write','create','rename','unlink']:assert not av('chre','sensors_persist_file','file',perm)
 # Actual ext4 xattrs of /vendor/dsp, /sdsp, factory skel/nanoapp files:
 # adsprpcd_file, not generic vendor_file. Config and RFSA also checked.
 for perm in ['read','open','getattr','map']:
  assert av('chre','vendor_default_prop','file',perm)
 for t in ['adsprpcd_file','vendor_file','vendor_configs_file']:
  for x in ['dir','file']:
   for perm in ['read','open','getattr'] + (['search'] if x=='dir' else ['map']):
    assert av('chre',t,x,perm),(name,t,x,perm)
   assert not av('chre',t,x,'write')
 for perm in ['open','read','ioctl','getattr']:
  assert av('chre','dmabuf_system_heap_device','chr_file',perm)==expect,(name,perm)
  assert av('chre','vendor_flame_sdsp_rpc_device','chr_file',perm)==expect,(name,perm)
 print(name,'effective native SDSP/unchanged SSC/other HAL deny/no registry or status write verified')
