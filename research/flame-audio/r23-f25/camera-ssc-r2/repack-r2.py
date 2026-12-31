#!/usr/bin/env python3
"""Reconstruct paired engineering RAM kit from exact original template and audited modules."""
import argparse, gzip, hashlib, json, struct, shutil
from pathlib import Path
ap=argparse.ArgumentParser()
ap.add_argument("work",type=Path)
ap.add_argument("--abi",type=Path,required=True)
ap.add_argument("--dest",type=Path,required=True)
args=ap.parse_args()
p=args.work.resolve()
o=p/'out'; w=p/'vendor-work'
sha=lambda x:hashlib.sha256(x).hexdigest()
def align(n,a=4096): return (n+a-1)//a*a
def bootid(parts):
    h=hashlib.sha1()
    for b in parts:h.update(b);h.update(struct.pack('<I',len(b)))
    return h.digest()
def unpack(x):
    u=lambda i:struct.unpack_from('<I',x,i)[0]
    assert x[:8]==b'ANDROID!' and (u(36),u(40),u(1644))==(4096,2,1660)
    assert (u(12),u(20),struct.unpack_from('<Q',x,1652)[0])==(0x10008000,0x11000000,0x11f00000)
    pos=4096;parts=[]
    for at in (8,16,24,1632,1648):
        n=u(at);end=pos+align(n)
        assert end<=len(x) and not any(x[pos+n:end])
        parts.append(x[pos:pos+n]);pos=end
    assert pos==len(x) and x[576:596]==bootid(parts)
    return parts
def cpio(b):
    i=0;out=[]
    while b[i:i+6]==b'070701':
        h=b[i:i+110];a=[int(h[6+j*8:14+j*8],16) for j in range(13)]
        name=b[i+110:i+110+a[11]-1].decode()
        off=align(i+110+a[11],4);end=align(off+a[6],4)
        assert end<=len(b) and not any(b[off+a[6]:end])
        out.append((name,h,b[i+110:off],b[off:off+a[6]],b[i:end]));i=end
        if name=='TRAILER!!!':assert not any(b[i:]);break
    assert out[-1][0]=='TRAILER!!!'
    return out
old=(w/'2-ram.img').read_bytes();loader=(w/'1-loader.img').read_bytes();parts=unpack(old)
assert sha(loader)=='0d59ef26bbf70e63d68a53dd1d30cab0590c1a7315c6183d2a0a216bb731badc'
assert sha(parts[1])=='a443971b11c758ff10c6abff660d82165e8fbc74f3a3a223744b3f1e8cdaa0b1'
abi=json.loads(args.abi.read_text())
assert abi['release']=='6.18.39-4k-g3dd93d5f1d92-dirty-f25-camssc-r2'
mods={Path(m['module']).name:(p/m['module'],m['sha256']) for m in abi['modules'] if m['kind']=='ram_boot'}
assert len(mods)==8
changes={};out=[]
for name,h,prefix,data,raw in cpio(gzip.decompress(parts[1])):
    if name.startswith('drivers/') and name.endswith('.ko'):
        f,expected=mods[Path(name).name];b=f.read_bytes();assert sha(b)==expected
        out.append(h[:54]+f'{len(b):08x}'.encode()+h[62:]+prefix+b+bytes(align(len(b),4)-len(b)))
        changes[name]=expected
    else:out.append(raw)
assert len(changes)==8
b=b''.join(out);b+=bytes(align(len(b),512)-len(b))
newrd=gzip.compress(b,mtime=0,compresslevel=9)
newparts=[(o/'arch/arm64/boot/Image.gz').read_bytes(),newrd,parts[2],parts[3],(o/'arch/arm64/boot/dts/qcom/sm8150-google-flame.dtb').read_bytes()]
header=bytearray(old[:4096]);cmd=bytes(header[64:576]).split(b'\0')[0]
assert not any(header[608:1632])
cmd+=b' androidboot.flame_sensor_registry=1'
assert b'flame_slpi_manual_boot' not in cmd and b'qcom,skip-init' not in cmd
assert len(cmd)<512
header[64:576]=cmd.ljust(512,b'\0')
for i,data in ((8,newparts[0]),(16,newparts[1]),(1648,newparts[4])):struct.pack_into('<I',header,i,len(data))
header[576:596]=bootid(newparts)
image=bytes(header)+b''.join(x+bytes(align(len(x))-len(x)) for x in newparts)
assert len(image)<=64*1024**2 and unpack(image)==newparts
before=cpio(gzip.decompress(parts[1]));after=cpio(gzip.decompress(newrd))
assert [e[0] for e in before]==[e[0] for e in after]
for x,y in zip(before,after):
    if x[0] not in changes:assert x[4]==y[4]
    else:assert sha(y[3])==changes[x[0]]
kit=args.dest/'kit';kit.mkdir(parents=True,exist_ok=False)
(kit/'1-loader.img').write_bytes(loader);(kit/'2-ram.img').write_bytes(image)
(kit/'SHA256SUMS').write_text(f'{sha(loader)}  1-loader.img\n{sha(image)}  2-ram.img\n')
(args.dest/'BUILD.json').write_text(json.dumps({'loader':sha(loader),'ram':sha(image),'dtb':sha(newparts[4]),'kernel':sha(newparts[0]),'release':abi['release'],'modules':changes,'cmdline':cmd.decode(),'baseline_ramdisk':sha(parts[1]),'non_module_records_unchanged':True,'paired_vendor_mandatory':True},indent=2))
print('RAM layout verified; paired vendor mandatory:',sha(image),len(image))
