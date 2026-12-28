#!/usr/bin/env python3
"""Check the exact R19/R20 FDT semantic delta: USB PRESENT reference only."""
import hashlib,struct,sys
from pathlib import Path
assert len(sys.argv)==3
H=lambda b:hashlib.sha256(b).hexdigest()
def tree(data):
 magic,total,off,stroff,resoff,ver,last,boot,strsize,structsize=struct.unpack_from('>10I',data)
 assert magic==0xd00dfeed and total==len(data)
 reserves=[];q=resoff
 while True:
  a,b=struct.unpack_from('>2Q',data,q);q+=16
  if not a and not b:break
  reserves.append((a,b))
 nodes={};stack=[];q=off
 while q<off+structsize:
  t=struct.unpack_from('>I',data,q)[0];q+=4
  if t==1:
   end=data.index(b'\0',q);stack.append(data[q:end].decode());q=(end+4)&~3;path='/'+'/'.join(stack[1:]);assert path not in nodes;nodes[path]={}
  elif t==2:stack.pop()
  elif t==3:
   size,nameoff=struct.unpack_from('>2I',data,q);q+=8;k=data[stroff+nameoff:data.index(b'\0',stroff+nameoff)].decode();path='/'+'/'.join(stack[1:]);assert k not in nodes[path];nodes[path][k]=data[q:q+size];q=(q+size+3)&~3
  elif t==4:pass
  elif t==9:break
  else:raise ValueError(t)
 assert not stack
 return nodes,(ver,last,boot,tuple(reserves))
def cell(b):assert len(b)==4;return struct.unpack('>I',b)[0]
a,b=[Path(x).read_bytes() for x in sys.argv[1:]]
assert H(a)=='b030aa5aef718d7515178e6051bc97c98ef5789980c83ac06c949933442b6d40';assert H(b)=='10c423ad1c7b4dbc5514f47d095e3f46168cb394f54bf87a8429542b544153af'
f,fh=tree(a);g,gh=tree(b);assert fh==gh and f.keys()==g.keys()
refs=[p for p in g if 'google,flame-vbus-status' in g[p]];assert len(refs)==1;usb=refs[0]
providers=[p for p,n in g.items() if p.endswith('/usb-in-status@1300') and 'phandle' in n and cell(n['phandle'])==cell(g[usb]['google,flame-vbus-status'])];assert len(providers)==1;provider=providers[0]
assert b'qcom' in g[usb]['compatible'] and f[provider]['compatible']==g[provider]['compatible'];assert 'google,flame-vbus-status' not in f[usb] and 'phandle' not in f[provider]
mp={};newnums=set();forbidden=set()
for p,n in f.items():
 for k in ('phandle','linux,phandle'):
  if k in n:
   x,y=cell(n[k]),cell(g[p][k]);assert x not in mp or mp[x]==y;assert y not in newnums or mp.get(x)==y;mp[x]=y;newnums.add(y)
assert cell(g[provider]['phandle']) not in newnums
changed=set();changed_cells=0
for p,n in f.items():
 extra=set(g[p])-set(n);assert not(set(n)-set(g[p]));assert extra==({'google,flame-vbus-status'} if p==usb else {'phandle'} if p==provider else set()),(p,extra)
 for k,v in n.items():
  w=g[p][k]
  if v==w:continue
  assert len(v)==len(w) and len(v)%4==0,(p,k)
  for i in range(0,len(v),4):
   x,y=cell(v[i:i+4]),cell(w[i:i+4]);assert x==y or mp.get(x)==y,(p,k,i)
   if x!=y:changed_cells+=1
  changed.add(k)
# Audit only actual phandle-capable properties; no literal reg/status/role/speed etc.
allowed={'gpios','trip','required-opps','io-channels','phandle','linux,phandle','clocks','assigned-clocks','assigned-clock-parents','interrupt-parent','interrupts-extended','interconnects','power-domains','resets','phys','iommus','memory-region','sound-dai','audio-routing','remote-endpoint','mboxes','qcom,smem-states','qcom,smem','qcom,smp2p','qcom,rpmh-rsc','qcom,cmd-db','qcom,qmp','qcom,ice','qcom,apr-core','google,apr-core','google,calibration-owner','gpio-ranges','cpu','opp-shared','operating-points-v2','thermal-sensors','cooling-device','qcom,remote-pid','nvmem-cells','qcom,limits','qcom,glink-edge'}
# Supply, GPIO, pinctrl and other verified provider-specific reference fields are
# separately recognized by their standard property names.
unknown=[x for x in changed if x not in allowed and not x.endswith(('-supply','-gpios','-gpio','-phandle','-handle')) and not x.startswith('pinctrl-')]
print('FDT nodes',len(f),'old real phandle values',len(mp),'renumbered raw cells',changed_cells,'properties',sorted(changed));print('USB wrapper:',usb,'physical provider:',provider,'exact new properties only');print('Other changed-property names requiring explicit review:',unknown)
assert not unknown,unknown
print('PASS exact R20 USB reference and phandle-only renumbering; all other node/property semantics unchanged')
