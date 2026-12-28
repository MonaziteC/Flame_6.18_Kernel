#!/usr/bin/env python3
"""Check compiled R13 DTB against the exact R12 on-device baseline.
No fdt modifications; resolve changed phandles rather than comparing indices.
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

def canonical(name,v,nodes,refs):
 if name=='sound-dai':
  c=cells(v);out=[];i=0
  while i<len(c):
   dev=refs[c[i]];i+=1;count=u32(nodes[dev]['#sound-dai-cells']);args=c[i:i+count];assert len(args)==count;i+=count
   out.append((dev,args))
  return out
 if name.startswith('pinctrl-') or name=='memory-region':return [refs[x] for x in cells(v)]
 raise AssertionError(f'Unrecognized changed property: {name}')

assert len(sys.argv)==3, 'usage: verify-r13-dtb.py EXACT_R12_DTB COMPILED_R13_DTB'
old_path,new_path=sys.argv[1:];old_sha=hashlib.sha256(p.Path(old_path).read_bytes()).hexdigest();assert old_sha=='51ea6a2d44efe1303dd7efb37ee06f612aaf129103ebf5c820cf980374d169a2',old_sha
old,old_refs=parse(old_path);new,new_refs=parse(new_path)
owner='/audio-calibration';assert set(new)-set(old)=={owner} and not set(old)-set(new)
n=new[owner];assert set(n)=={'compatible','iommus','google,apr-core','status','phandle'},set(n)
assert n['status']==b'okay\0' and n['compatible']==b'google,flame-audio-calibration\0'
prov,sid,mask=cells(n['iommus']);assert (sid,mask)==(0x1b21,0)
core=new_refs[u32(n['google,apr-core'])];assert core.endswith('/glink-edge/apr/service@3') and new[core]['compatible']==b'qcom,q6core\0'
assert new_refs[prov]=='/soc@0/iommu@15000000'
assert '/sound' in old and 'google,calibration-owner' not in old['/sound']
assert new_refs[u32(new['/sound']['google,calibration-owner'])]==owner
# The feedback DAI was already in the exact packaged R12 DTB. Ensure byte-for-byte identical properties.
feedback='/soc@0/remoteproc@17300000/glink-edge/apr/service@4/dais/dai@39'
assert old[feedback]==new[feedback] and u32(new[feedback]['reg'])==0x39
changes=[];new_refs_count=0;explicit_links=0
for k,v in old.items():
 for prop in v.keys()|new[k].keys():
  a,b=v.get(prop),new[k].get(prop)
  if a==b:continue
  changes.append((k,prop))
  if prop=='phandle':
   if a is None:assert k==core;new_refs_count+=1
   else:assert old_refs[u32(a)]==new_refs[u32(b)]==k
  elif k=='/sound' and prop=='google,calibration-owner':
   assert a is None and new_refs[u32(b)]==owner;explicit_links+=1
  else:
   assert a is not None and b is not None and canonical(prop,a,old,old_refs)==canonical(prop,b,new,new_refs),(k,prop)
assert new_refs_count==1 and explicit_links==1
print('PASS exact R12 source SHA:',old_sha)
print('PASS R13 compiled DTB SHA:',hashlib.sha256(p.Path(new_path).read_bytes()).hexdigest())
print('PASS one new enabled dedicated platform owner, existing CORE phandle, sound managed-link reference; no existing effective property changes')
print('PASS exact R12 dai@39 properties unchanged:', len(new[feedback]),'properties')
print('PASS all',len(changes)-explicit_links,'existing phandle changes resolve identically')
