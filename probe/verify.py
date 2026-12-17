"""Verify v0/v2 image layout and byte-for-byte payloads before use."""
from pathlib import Path
from struct import unpack_from
from gzip import decompress
def read(p):
    return Path(p).read_bytes()
def align(n):
    return (n+4095) & ~4095
def check(test, label):
    if not test:
        raise ValueError(label)
def header(p, version):
    b=read(p)
    check(b[:8]==b'ANDROID!' and len(b)<=64*1024**2, p)
    k,ka,r,ra,second,_,_,page,v=unpack_from('<9I',b,8)
    check((page,v,second)==(4096,version,0),'header')
    check(ka==(0x8000 if v==0 else 0x10008000),'kernel address')
    if v==0:
        check(r==0 and len(b)==4096+align(k),'v0 size')
        check(b[4096:4096+k]==read('stage1/loader.gz')+read('stage1/loader.dtb'),'loader')
    else:
        check(ra==0x11000000 and b'rdinit=/init' in b[64:576],'ramdisk address or cmdline')
        check(unpack_from('<IQI',b,1632)==(0,0,1660),'v1 fields')
        d,da=unpack_from('<IQ',b,1648)
        check(da==0x11f00000,'dtb address')
        a=4096+align(k)
        c=a+align(r)
        check(decompress(b[4096:4096+k])==read('kernel/artifacts/Image'),'kernel')
        check(b[a:a+r]==read('ramdisk.gz'),'ramdisk')
        check(b[c:c+d]==read('kernel/artifacts/sm8150-google-flame.dtb'),'dtb')
        check(len(b)==c+align(d),'v2 size')
    print(p,len(b),'bytes checked')
header('kit/1-loader.img',0)
header('kit/2-ram.img',2)
