import struct,hashlib,gzip,pathlib
from pathlib import Path as P
def u(b,i):return struct.unpack_from('<I',b,i)[0]
def pad(x):return x+b'\0'*(-len(x)%4096)
def uid(a):return hashlib.sha1(b''.join(x+struct.pack('<I',len(x)) for x in a)).digest()
def unpack(b):
 assert b[:8]==b'ANDROID!' and u(b,36)==4096 and u(b,40)==2
 sz=[u(b,i) for i in (8,16,24,1632,1648)]
 print(sz,len(b))
 a=[];pos=4096
 for l in sz:a.append(b[pos:pos+l]);pos+=len(pad(a[-1]))
 print(pos,uid(a).hex(),b[576:596].hex())
 assert uid(a)==b[576:596] and pos==len(b) and sz[2:4]==[0,0]
 return a
b=P('a15/pkg/kit/2-ram.img').read_bytes();a=unpack(b)
P('a16/base.dtb').write_bytes(a[-1]);P('a16/ramdisk').write_bytes(a[1])
import re
kernel=P('repo/phone-out/arch/arm64/boot/Image').read_bytes()
assert gzip.decompress(a[0])[:4]==kernel[:4] and kernel[56:60]==b'ARM\x64'
banner=next(b for b in re.findall(b'Linux version 6[.]18[^\x00\n]+',kernel) if re.search(b'#[0-9]+ SMP', b))
assert b'6.18.39-4k-g3dd93d5f1d92-dirty' in banner and b'[FLAME-RR] DCS applied' in kernel
print(banner)
a[0]=gzip.compress(kernel,6,mtime=0)
assert a[-1]==P("a15/f15.dtb").read_bytes() and b"Flame normal setup recovery" in kernel
h=bytearray(b[:4096])
struct.pack_into('<I',h,8,len(a[0]));struct.pack_into('<I',h,1648,len(a[-1]));h[576:596]=uid(a)
new=h+b''.join(map(pad,a));dest=P('a16/pkg/kit/2-ram.img');dest.write_bytes(new)
saved=unpack(dest.read_bytes())
assert saved==a and gzip.decompress(saved[0])==kernel
print(hashlib.sha256(new).hexdigest())
