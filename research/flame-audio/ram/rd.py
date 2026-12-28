import gzip
from pathlib import Path as P
def parse(r):
 i=0
 while True:
  assert r[i:i+6]==b'070701'
  n=int(r[i+94:i+102],16);k=int(r[i+54:i+62],16)
  name=r[i+110:i+109+n].decode()
  j=(i+110+n+3)&~3
  yield name,(r[i:j],r[j:j+k])
  if name=='TRAILER!!!':return
  i=(j+k+3)&~3
old=dict(parse(gzip.decompress(P('r7/ramdisk').read_bytes())))
new=P('r10/mount-android').read_bytes()
out=bytearray()
for name,(h,data) in old.items():
 if name.lstrip('./')=='mount-android':
  for v in [b'vibrator-service.cs40l25.rc',b'vibrator-service.cs40l25.xml']:
   assert v in data and v not in new
  for v in [b'ram.rc.thermal',b'ram.rc.usb']:assert v in data and v in new
  print(name,len(data),len(new))
  data=new;h=h[:54]+('%08x'%len(data)).encode()+h[62:]
 out+=h+data+bytes(-len(data)%4)
out+=bytes(-len(out)%512)
assert len(set(dict(parse(bytes(out))).items())-set(old.items()))==1
P('r10/ramdisk').write_bytes(gzip.compress(out,9,mtime=0))
