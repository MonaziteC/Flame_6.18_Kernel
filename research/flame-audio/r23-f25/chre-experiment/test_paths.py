#!/usr/bin/env python3
"""Test actual generated CHRE-only route with Linux openat2."""
from pathlib import Path as P
import tempfile as T,ctypes as C,subprocess as S,sys,errno
src=P(sys.argv[1]).resolve()
with T.TemporaryDirectory(prefix='chre-fs-',dir='/dev/shm')as d:
 root=P(d);ram=root/'ram';dsp=root/'dsp';rf=root/'rfsa';cfg=root/'cfg'
 for v in (ram,ram/'registry',dsp,dsp/'sdsp',rf,cfg):v.mkdir()
 (ram/'registry'/'seed').write_text('R');(ram/'sns_reg_version').write_text('1')
 (dsp/'sdsp'/'known.so').write_text('D');(root/'outside').write_text('X');(cfg/'cal').write_text('C')
 (dsp/'sdsp'/'escape').symlink_to(root/'outside')
 out=root/'fixture.so';defs=dict(FLAME_RAM_ANCHOR=root,FLAME_RAM_RELATIVE='ram',FLAME_RAM_ROOT=ram,FLAME_DSP_ROOT=dsp,FLAME_RFSA_ROOT=rf,FLAME_CONFIG_ROOT=cfg)
 S.run(['cc','-std=gnu11','-shared','-fPIC','-pthread','-I',str(src),*['-D'+k+'="'+str(v)+'"' for k,v in defs.items()],str(src/'flame_sensor_paths.c'),'-o',out],check=True)
 lib=C.CDLL(str(out),use_errno=True);lib.flame_fopen.argtypes=[C.c_char_p,C.c_char_p];lib.flame_fopen.restype=C.c_void_p
 libc=C.CDLL(None);libc.fclose.argtypes=[C.c_void_p]
 def chk(p,mode,ok):
  h=lib.flame_fopen(p.encode(),mode.encode());assert bool(h)==ok,(p,mode,C.get_errno())
  if h:assert libc.fclose(h)==0
 chk('/vendor/dsp/sdsp/known.so','r',True)
 for p in ('/vendor/dsp/sdsp/known.so','/persist/sensors/registry/sns_reg_version','/mnt/vendor/persist/sensors/registry/registry/seed','/vendor/etc/sensors/config/cal','/sys/devices/soc0/soc_id','/data/local/tmp/no','/vendor/dsp/sdsp/escape','/vendor/dsp/sdsp/../../outside'):
  chk(p,'wb',False)
  if not p.endswith('known.so'):chk(p,'r',False)
 assert (ram/'registry'/'seed').read_text()=='R' and (dsp/'sdsp'/'known.so').read_text()=='D'
 print('CHRE private resolver real openat2: vendor DSP read allowed, all writes + registry/config/sysfs/escape denied')
