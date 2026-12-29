#!/usr/bin/env python3
"""Repack only the verified Flame F10 boot-v2 DTB. Use a separate output."""
from pathlib import Path
import struct,hashlib,subprocess,sys,re
sha=lambda b:hashlib.sha256(b).hexdigest()
u=lambda b,i:struct.unpack_from('<I',b,i)[0]
def bid(xs):
 return hashlib.sha1(b''.join(x+struct.pack('<I',len(x)) for x in xs)).digest()
def split(b):
 assert b[:8]==b'ANDROID!' and u(b,36)==4096 and u(b,40)==2 and u(b,1632)==u(b,24)==0
 pos=4096
 a=[]
 for i in [8,16,24,1632,1648]:
  size=u(b,i)
  a.append(b[pos:pos+size]);pos+=(size+4095)&~4095
 assert pos==len(b) and b[576:596]==bid(a)
 return a
def dt(b):
 return subprocess.check_output(['dtc','-q','-I','dtb','-O','dts','-s'],input=b).decode()
def check(old,new):
 x,y=dt(old),dt(new)
 k='pins = "gpio131", "gpio133", "gpio134";'
 assert x.count(k)==1 and x.replace(k,k[:-1]+', "gpio135";')==y and y.count('"gpio135"')==1
 node=y.split('tert-mi2s-active-state {',1)[1].split('};',1)[0]
 for s in ['"gpio135"','function = "ter_mi2s";','drive-strength = <0x08>;','bias-disable;']:
  assert s in node
 link=re.search(r'phandle = <(0x[0-9a-f]+)>;',node)[1]
 card=y.split('\n\tsound {',1)[1].split('mm1-dai-link {',1)[0]
 assert 'pinctrl-names = "default";' in card and f'pinctrl-0 = <{link}>;' in card
if __name__=='__main__':
 src,newdt,dst=map(Path,sys.argv[1:])
 b=src.read_bytes()
 assert sha(b)=='e1777debe032d69a675ec2442d4fd94f246dc0037814dcea346258100ccc01e7'
 a=split(b)
 new=newdt.read_bytes()
 check(a[-1],new)
 prefix=b[:len(b)-((len(a[-1])+4095)&~4095)]
 out=bytearray(prefix+new+b'\0'*(-len(new)%4096))
 struct.pack_into('<I',out,1648,len(new))
 out[576:596]=bid(a[:-1]+[new])
 assert split(out)==a[:-1]+[new] and len(out)==len(b)
 assert src.resolve()!=dst.resolve()
 dst.write_bytes(out)
 print('verified',sha(out))
