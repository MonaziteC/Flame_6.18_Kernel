#!/usr/bin/env python3
"""R7 temporary RAM kit packer. Read exact R6 template, never patch boot code."""
import argparse,gzip,hashlib,json,struct
from pathlib import Path

PAGE=4096
LOADER_SHA='0d59ef26bbf70e63d68a53dd1d30cab0590c1a7315c6183d2a0a216bb731badc'
BASE_SHA='a32e9c45d0b1cfe680ba93ba649e82e05c10edea4520cb7b3721588ebbfb0700'
DTB_SHA='7aa5cee0b12b462ae85f3a7405096b428fc087c96f7650fabfe949a99c93f05d'
BASE_RD='9d6230bcb0017eaeaaad432c307c27762c6281d5d39da496aed681dd2d048509'
BASE_KERNEL='b7386896d0c5b7179d7b766b3530fd62ff73b52c87313e1fe704fa3e3577080c'
NEEDED=frozenset('boot_watch.ko flamelog.ko ftm5.ko i2c-qcom-geni.ko max1720x_battery.ko pm8941-pwrkey.ko qcom_tsens.ko rtc-pm8xxx.ko'.split())
IDX=(8,16,24,1632,1648)
sha=lambda b:hashlib.sha256(b).hexdigest()
def align(n,a=PAGE):return (n+a-1)//a*a
def bootid(parts):
 h=hashlib.sha1()
 for b in parts:h.update(b);h.update(struct.pack('<I',len(b)))
 return h.digest()
def unpack(blob):
 assert PAGE<=len(blob)<=64*1024**2 and blob[:8]==b'ANDROID!'
 u=lambda i:struct.unpack_from('<I',blob,i)[0]
 assert (u(36),u(40),u(1644))==(PAGE,2,1660)
 assert (u(12),u(20),struct.unpack_from('<Q',blob,1652)[0])==(0x10008000,0x11000000,0x11f00000)
 off=PAGE;parts=[]
 for i in IDX:
  size=u(i);end=off+align(size);assert end<=len(blob) and not any(blob[off+size:end])
  parts.append(blob[off:off+size]);off=end
 assert off==len(blob) and blob[576:596]==bootid(parts)
 return blob[:PAGE],parts
def compose(header,parts):
 h=bytearray(header);assert len(parts)==5
 for i,b in zip(IDX,parts):struct.pack_into('<I',h,i,len(b))
 h[576:596]=bootid(parts)
 result=bytes(h)+b''.join(b+bytes(align(len(b))-len(b)) for b in parts)
 assert unpack(result)==(bytes(h),list(parts))
 return result
def walk(data):
 i=0;out=[];names=set()
 while i+110<=len(data):
  h=data[i:i+110];assert h[:6]==b'070701'
  a=[int(h[6+j*8:14+j*8],16) for j in range(13)];n=a[11];sz=a[6]
  assert 1<=n<=4096 and sz<=32*1024**2
  no_end=i+110+n;assert no_end<=len(data) and data[no_end-1]==0
  name=data[i+110:no_end-1].decode('utf-8');assert name not in names;names.add(name)
  start=align(no_end,4);end=align(start+sz,4)
  assert end<=len(data) and not any(data[no_end:start]) and not any(data[start+sz:end])
  out.append((name,h,data[i+110:start],data[start:start+sz],data[i:end]));i=end
  if name=='TRAILER!!!':
   assert sz==0 and not any(data[i:]);return out
 raise ValueError('missing CPIO trailer')
def mod_vermagic(b):
 assert b[:6]==b'\x7fELF\x02\x01' and struct.unpack_from('<HH',b,16)==(1,183)
 ofs=struct.unpack_from('<Q',b,40)[0];ents,num,idx=struct.unpack_from('<HHH',b,58)
 assert ents>=64 and num and idx<num and ofs+num*ents<=len(b)
 def section(n):
  i=ofs+n*ents;name,typ=struct.unpack_from('<II',b,i);off,size=struct.unpack_from('<QQ',b,i+24)
  if typ==8:return name,b''
  assert off+size<=len(b);return name,b[off:off+size]
 st=section(idx)[1];info=[]
 for j in range(num):
  name,raw=section(j)
  if st[name:].split(b'\0',1)[0]==b'.modinfo':info.extend(v[9:].decode('ascii') for v in raw.split(b'\0') if v.startswith(b'vermagic='))
 assert len(info)==1,info
 return info[0]
def rebuild_ram(old,modules,release):
 assert set(modules)==NEEDED
 records=walk(old);new=[];found=set()
 for name,h,prefix,data,raw in records:
  if name.startswith('drivers/') and name.endswith('.ko'):
   leaf=Path(name).name;assert leaf in modules and leaf not in found
   payload=modules[leaf];old_vm=mod_vermagic(data);new_vm=mod_vermagic(payload)
   assert old_vm.split()[1:]==new_vm.split()[1:] and new_vm.split()[0]==release,(leaf,new_vm)
   assert old_vm.split()[0]!=release,leaf
   new.append(h[:54]+f'{len(payload):08x}'.encode()+h[62:]+prefix+payload+bytes(align(len(payload),4)-len(payload)))
   found.add(leaf)
  else:new.append(raw)
 assert found==NEEDED
 result=b''.join(new);result+=bytes(align(len(result),512)-len(result))
 assert [r[0] for r in walk(result)]==[r[0] for r in records]
 return result
def main():
 p=argparse.ArgumentParser(description=__doc__)
 for n in ('base-kit','out','ext','dest'):p.add_argument('--'+n,type=Path,required=True)
 p.add_argument('--release',required=True)
 a=p.parse_args();base=a.base_kit/'2-ram.img';first=a.base_kit/'1-loader.img'
 loader=first.read_bytes();old=base.read_bytes();assert sha(loader)==LOADER_SHA and sha(old)==BASE_SHA
 header,parts=unpack(old)
 assert sha(parts[0])==BASE_KERNEL and sha(parts[1])==BASE_RD and sha(parts[4])==DTB_SHA and not any(parts[2:4])
 assert header[64:576].split(b'\0',1)[0].count(b'androidboot.flame_sensor_registry=1')==1
 assert (a.out/'include/config/kernel.release').read_text().strip()==a.release and 'camssc-r2' not in a.release and a.release.endswith('-f25-r7')
 d=a.out/'arch/arm64/boot';kg=(d/'Image.gz').read_bytes();raw=gzip.decompress(kg)
 assert raw==(d/'Image').read_bytes() and raw[56:60]==b'ARMd' and b'Linux version '+a.release.encode()+b' ' in raw
 dtb=(d/'dts/qcom/sm8150-google-flame.dtb').read_bytes();assert sha(dtb)==DTB_SHA and dtb==parts[4]
 ext=[x for x in a.ext.rglob('*.ko') if x.is_file()]
 assert len(ext)==len(NEEDED) and {x.name for x in ext}==NEEDED
 modules={x.name:x.read_bytes() for x in ext}
 ram=gzip.compress(rebuild_ram(gzip.decompress(parts[1]),modules,a.release),mtime=0,compresslevel=9)
 result=compose(header,[kg,ram,parts[2],parts[3],parts[4]])
 assert result[64:576]==header[64:576] and result[608:1632]==header[608:1632]
 a.dest.mkdir(parents=True,exist_ok=False)
 (a.dest/'1-loader.img').write_bytes(loader);(a.dest/'2-ram.img').write_bytes(result)
 (a.dest/'SHA256SUMS').write_text(f'{sha(loader)}  1-loader.img\n{sha(result)}  2-ram.img\n')
 print(json.dumps({'release':a.release,'base_ram':BASE_SHA,'loader':sha(loader),'ram':sha(result),'bytes':len(result),'kernel':sha(kg),'dtb':sha(dtb),'ramdisk':sha(ram),'modules':{k:sha(v) for k,v in modules.items()},'cmdline_unchanged':True},indent=2))
if __name__=='__main__':main()

