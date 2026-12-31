#!/usr/bin/env python3
import argparse, hashlib, re, subprocess, tempfile
from pathlib import Path
p=argparse.ArgumentParser()
for k in ('old','new','hal','ipa','ipa-signature','public-key-cpp','base','crypto','cxx'):
 p.add_argument('--'+k,required=True,type=Path)
a=p.parse_args()
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
def syms(f):
 out={}
 for l in subprocess.check_output(['readelf','--dyn-syms','-W',str(f)],text=True).splitlines():
  p=l.split()
  if len(p)>=8 and p[0].endswith(':') and p[0][:-1].isdigit():
   v=(p[3],p[4],p[5],p[6]=='UND',int(p[2]))
   assert p[7] not in out or out[p[7]]==v,(f,p[7])
   out[p[7]]=v
 return out
def needed(f):
 s=subprocess.check_output(['readelf','-d',str(f)],text=True)
 assert not re.search(r'\((RPATH|RUNPATH)\)',s)
 return re.findall(r'\(NEEDED\).*?\[([^\]]+)\]',s)
old,new=syms(a.old),syms(a.new)
assert sha(a.old)=='78a3875103361d03bf6ae0d3d89846a609d350c7d658703f17b2148ce14392b0'
assert sha(a.new)=='aa68808681fd3faea2f22423925bf0647bb219c323a45a076a0411c4b1792f58'
assert old.keys()<=new.keys()
for n,x in old.items():
 y=new[n];assert x[:4]==y[:4],(n,x,y)
 if x[0] in ('OBJECT','TLS'):assert x[4]==y[4],(n,x,y)
assert {k for k,v in old.items() if v[3]}=={k for k,v in new.items() if v[3]}
assert needed(a.new)==needed(a.old)==['libcamera-base.so','libcrypto.so','libc++_shared.so','libdl.so','libc.so']
print('PASS existing dynamic names/types/binding/visibility/object sizes',len(old),'retained; added',len(new)-len(old),'no new imports')
for f,pin in ((a.hal,'f2b6f7dca9b45b0bf0ac0b51882dd4c8854e10db364876f8a4b749e7d8a4766d'),
              (a.ipa,'5fa51c1a734ce33f13204b299e4a19893c6187f3b62c4cac0c6538b6b4b2ab5e'),
              (a.base,'db0dc3c0e01431a284ca9d7391bf16df654e0162b7838582a378af563c0df29d'),
              (a.crypto,'ba2c136138784fbd59f5f3e8eae3a2af510ff3777ff4fb43c1b4bf92ccf5b73e'),
              (a.cxx,'f9992c4ba6b7c5a716e3a202fceb1ce029d6a2b0605838ac6b3219f489dd7970')):
 assert sha(f)==pin,(f,sha(f))
def bare(n):return n.split('@',1)[0]
def defs(s):return {bare(k) for k,v in s.items() if not v[3]}
def unds(s):return {bare(k) for k,v in s.items() if v[3]}
for f in (a.hal,a.ipa):
 imports=unds(syms(f))&defs(old)
 assert imports and imports<=defs(new)
 print('PASS unchanged consumer',f.name,len(imports),'old core imports retained')
for f in (a.base,a.crypto,a.cxx):
 imports=unds(old)&defs(syms(f))
 assert imports and imports<=unds(new)
 print('PASS unchanged dependency',f.name,len(imports),'original imports unchanged')
assert sha(a.ipa_signature)=='0e1e9fc495b38e837cfa345e05e94fe8c23d361907dd11708d02740a7c839214'
q=a.public_key_cpp.read_text().split('IPAManager::publicKeyData_[] = {',1)[1].split('};',1)[0]
der=bytes(int(x,16) for x in re.findall(r'0x([0-9a-fA-F]{2})\b',q))
assert len(der)==294 and hashlib.sha256(der).hexdigest()=='2d8fa66c3c4bd95be0d2b34e729b11e8ae16f41de2fe67bd368e23e0e1be0ff6'
assert a.old.read_bytes().count(der)==a.new.read_bytes().count(der)==1
with tempfile.TemporaryDirectory() as temp:
 t=Path(temp);(t/'pub.der').write_bytes(der)
 subprocess.run(['openssl','pkey','-pubin','-inform','DER','-in',str(t/'pub.der'),'-out',str(t/'pub.pem')],check=True)
 subprocess.run(['openssl','dgst','-sha256','-verify',str(t/'pub.pem'),'-signature',str(a.ipa_signature),str(a.ipa)],check=True)
print('PASS same embedded original public key + real detached original IPA signature verified; no private key read')
