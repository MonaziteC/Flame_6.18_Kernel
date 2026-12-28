#!/usr/bin/env python3
"""Check compiled R15 DTB against the exact R14 on-device baseline.
Only remove the two dedicated USBIN IRQ properties; all other nodes and values stay exact.
"""
import struct,pathlib as p,hashlib,sys

def u32(b,i=0):return struct.unpack_from('>I',b,i)[0]
def cells(b):
 assert len(b)%4==0
 return tuple(struct.unpack('>'+str(len(b)//4)+'I',b))
def parse(f):
 d=p.Path(f).read_bytes();h=struct.unpack_from('>10I',d);assert h[0]==0xd00dfeed and h[1]==len(d)
 s=d[h[2]:h[2]+h[9]];names=d[h[3]:h[3]+h[8]]
 i=0;stack=[];nodes={}
 while i<len(s):
  t=u32(s,i);i+=4
  if t==1:
   n=s.index(b'\0',i);nm=s[i:n].decode();i=(n+4)&~3
   path=('/'+nm if not stack else stack[-1].rstrip('/')+'/'+nm) if nm else '/'
   assert path not in nodes;stack.append(path);nodes[path]={}
  elif t==2:stack.pop()
  elif t==3:
   n,o=struct.unpack_from('>2I',s,i);i+=8
   name=names[o:names.index(b'\0',o)].decode();assert name not in nodes[stack[-1]]
   nodes[stack[-1]][name]=s[i:i+n];i=(i+n+3)&~3
  elif t==4:pass
  elif t==9:break
  else:raise ValueError(t)
 assert not stack
 refs={u32(v['phandle']):k for k,v in nodes.items() if 'phandle' in v}
 assert len(refs)==sum('phandle' in v for v in nodes.values())
 return nodes,refs

assert len(sys.argv)==3, 'usage: verify-r15-dtb.py EXACT_R14_DTB COMPILED_R15_DTB'
old_path,new_path=sys.argv[1:]
old_sha=hashlib.sha256(p.Path(old_path).read_bytes()).hexdigest()
assert old_sha=='0edb6b82fadccc6bf533b44615661c186dd5b6b6d15e960d5e9061db478a6239',old_sha
old,old_refs=parse(old_path);new,new_refs=parse(new_path)
node='/soc@0/spmi@c440000/pmic@2/usb-in-status@1300'
assert set(new)==set(old) and old_refs==new_refs
for k,v in old.items():
 if k==node:
  assert set(v)-set(new[k])=={'interrupts','interrupt-names'}
  assert set(new[k])=={'compatible','reg'}
  assert all(new[k][field]==v[field] for field in new[k])
 else:assert v==new[k],k
for identity in ('/audio-calibration','/sound','/soc@0/remoteproc@17300000/glink-edge/apr/service@4/dais/dai@39'):
 assert old[identity]==new[identity]
print('PASS exact R14 source SHA:',old_sha)
print('PASS compiled R15 DTB SHA:',hashlib.sha256(p.Path(new_path).read_bytes()).hexdigest())
print('PASS all',len(old)-1,'other nodes/properties and all existing phandles byte-for-byte unchanged')
print('PASS exact USBIN-only IRQ property removal; real readonly poll node retained:',node)
