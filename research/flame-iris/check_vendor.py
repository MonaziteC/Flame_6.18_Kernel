# SPDX-License-Identifier: GPL-2.0-only
"""Read-only metadata check for a local raw ext4 vendor and Flame DTB."""
from pathlib import Path
from tempfile import TemporaryDirectory
import struct,subprocess,sys,xml.etree.ElementTree as ET
image,dtb=sys.argv[1:]
def require(ok,msg):
 if not ok: raise ValueError(msg)
def prop(key):
 return subprocess.check_output(['fdtget','-tx',dtb,'/reserved-memory/memory@99000000',key],text=True).strip()
require(prop('reg')=='0 99000000 0 500000' and not prop('no-map'),'unexpected reservation')
with TemporaryDirectory() as tmp:
 def read(path):
  local=Path(tmp)/'asset'
  local.unlink(missing_ok=True)
  subprocess.run(['debugfs','-R','dump '+path+' asset',str(Path(image).resolve())],cwd=tmp,capture_output=True,check=True)
  return local.read_bytes()
 m=read('/firmware/venus.mdt')
 require(m[:6]==b'\x7fELF\x01\x01','not a 32-bit LE MDT')
 off=struct.unpack_from('<I',m,28)[0]
 step,n=struct.unpack_from('<HH',m,42)
 require(n==5 and step==32 and off+n*step<=len(m),'unexpected PHDR layout')
 loads=[]
 for i in range(n):
  kind,_,_,pa,fs,ms,flags,_=struct.unpack_from('<8I',m,off+step*i)
  require(len(read('/firmware/venus.b%02d'%i))==fs,'split size mismatch')
  if kind==1:
   require(0<fs<=ms and flags&0x8000000,'unexpected load segment')
   loads.append((pa,pa+ms))
 loads.sort()
 require(len(loads)==3 and all(a[1]<=b[0] for a,b in zip(loads,loads[1:])),'load layout')
 span=(loads[-1][1]-loads[0][0]+4095)&~4095
 require(span<=0x500000,'oversized image')
 print('5 fragments, 3 load segments, aligned span',hex(span),'reserved 0x500000')
 xml=ET.fromstring(read('/etc/media_codecs_c2.xml'))
 print('Declared only:',sorted(e.get('name') for e in xml.iter('MediaCodec')
       if e.get('type','').startswith('video/') and 'decoder' in e.get('name','')))
 for abi in ['lib','lib64']:
  data=read('/'+abi+'/libqcodec2.so')
  print(abi,'strings only:',[x.decode() for x in (b'/dev/video32',b'/dev/video33',b'msm_vidc_output_crop_payload') if x+b'\0' in data])
