#!/usr/bin/env python3
"""Check compiled R14 DTB against the exact R13 on-device baseline.
No fdt modifications; no existing property or device changes allowed.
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

assert len(sys.argv)==3, 'usage: verify-r14-dtb.py EXACT_R13_DTB COMPILED_R14_DTB'
old_path,new_path=sys.argv[1:]
old_sha=hashlib.sha256(p.Path(old_path).read_bytes()).hexdigest()
assert old_sha=='4fb97d2d2ebaa0dfadf5ba54ecd049f6b40f17ac96aadc13f663a3830052031d',old_sha
old,old_refs=parse(old_path);new,new_refs=parse(new_path)
node='/soc@0/spmi@c440000/pmic@2/usb-in-status@1300'
assert set(new)-set(old)=={node} and not set(old)-set(new),set(new)^set(old)
assert old_refs==new_refs
for k,v in old.items():assert v==new[k],k
n=new[node]
assert set(n)=={'compatible','reg','interrupts','interrupt-names'},set(n)
assert n['compatible']==b'google,flame-pm8150b-usbin-status\0'
assert cells(n['reg'])==(0x1300,)
assert cells(n['interrupts'])==(2,0x13,4,3,2,0x11,7,3)
assert n['interrupt-names']==b'usbin-plugin\0switcher-power-ok\0'
for identity in ('/audio-calibration','/sound','/soc@0/remoteproc@17300000/glink-edge/apr/service@4/dais/dai@39'):
 assert old[identity]==new[identity]
print('PASS exact R13 source SHA:',old_sha)
print('PASS compiled R14 DTB SHA:',hashlib.sha256(p.Path(new_path).read_bytes()).hexdigest())
print('PASS all',len(old),'existing nodes and every existing property/phandle byte-for-byte identical')
print('PASS exact single new readonly USBIN status node:',node)
