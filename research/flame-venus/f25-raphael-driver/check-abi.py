#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
from pathlib import Path
import hashlib,json,struct,sys
o,e=map(Path,sys.argv[1:3])
sym={}
for f in (o/'Module.symvers',e/'Module.symvers'):
 for l in f.read_text().splitlines():
  x=l.split()
  if len(x)>=2:
   crc=int(x[0],16); name=x[1].encode()
   assert name not in sym or sym[name]==crc,(f,name)
   sym[name]=crc
def sections(path):
 p=path.read_bytes()
 assert p[:6]==b'\x7fELF\x02\x01' and struct.unpack_from('<H',p,18)[0]==183
 shoff=struct.unpack_from('<Q',p,40)[0]
 ents,num,idx=struct.unpack_from('<3H',p,58)
 assert ents>=64 and shoff+ents*num<=len(p) and idx<num
 def sec(i):
  base=shoff+i*ents; no,typ=struct.unpack_from('<II',p,base)
  off,n=struct.unpack_from('<QQ',p,base+24)
  if typ==8:return no,b''
  assert off+n<=len(p)
  return no,p[off:off+n]
 names=sec(idx)[1]
 return {names[n:].split(b'\0')[0]:val for n,val in map(sec,range(num))},hashlib.sha256(p).hexdigest()
release=(o/'include/config/kernel.release').read_text().strip()
report=[]
assert {p.name for p in e.glob('*.ko')}=={'venus-core.ko','venus-dec.ko'}
for p in sorted(e.glob('*.ko')):
 s,sha=sections(p)
 modinfo=s[b'.modinfo'].split(b'\0')
 modes=[x.decode() for x in modinfo if x.startswith(b'vermagic=')]
 assert len(modes)==1 and modes[0].startswith('vermagic='+release+' ') and 'modversions' in modes[0]
 assert s[b'.BTF'] and s[b'.BTF.base']
 versions=s[b'__versions']; assert versions and len(versions)%64==0
 seen=set()
 for i in range(0,len(versions),64):
  crc=struct.unpack_from('<Q',versions,i)[0]
  name=versions[i+8:i+64].split(b'\0')[0]
  assert name and name not in seen and sym.get(name)==crc,(p,name,crc,sym.get(name))
  seen.add(name)
 report.append(dict(module=p.name,sha256=sha,vermagic=modes[0],crc_count=len(seen),btf=len(s[b'.BTF']),btf_base=len(s[b'.BTF.base'])))
print(json.dumps(dict(scope="offline R7 reference, not new research kernel",release=release,report=report),indent=2))
