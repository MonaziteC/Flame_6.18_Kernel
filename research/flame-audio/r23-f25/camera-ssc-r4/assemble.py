from pathlib import Path as P
import hashlib,zipfile
sha=lambda b:hashlib.sha256(b).hexdigest()
def digest(p):
 with open(p,'rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
old='5aa2e5fc932262a7a667504e23eefb4cb45d54af875715dab90ed29fc9a596cc'
assert digest('v.img')==old
mods=[]
for block,src,patch in [(176590,'orig/seed','seed'),(177607,'seed.rc','r4.rc'),(132160,'camera.msmnile.so','hal4.so')]:
 a=P(src).read_bytes();b=P(patch).read_bytes()
 assert len(b)<=len(a)
 mods.append((block*4096,a,b.ljust(len(a),b'\0')))
with open('v.img','r+b') as f:
 for off,a,b in mods:
  f.seek(off);assert f.read(len(a))==a
 for off,a,b in mods:
  f.seek(off);f.write(b)
print('new',digest('v.img'),flush=True)
with zipfile.ZipFile('Flame-F25-Camera-SSC-R3.zip') as z,z.open('vendor_Flame_R23-F25-Camera-SSC-R3.img') as oldfile,open('v.img','rb') as new:
 pos=0
 while a:=oldfile.read(1048576):
  expected=bytearray(a)
  for off,_,patch in mods:
   lo=max(pos,off);hi=min(pos+len(a),off+len(patch))
   if hi>lo:expected[lo-pos:hi-pos]=patch[lo-off:hi-off]
  assert new.read(len(a))==expected
  pos+=len(a)
 assert pos==941215744 and not new.read(1)
 print('verified full vendor byte comparison')
