#!/usr/bin/env python3
"""Independent R7 temporary RAM kit verifier; reads only."""
import argparse,gzip,hashlib,io,json,struct
from pathlib import Path
H=lambda b:hashlib.sha256(b).hexdigest()
ORIGINAL='a32e9c45d0b1cfe680ba93ba649e82e05c10edea4520cb7b3721588ebbfb0700'
LOADER='0d59ef26bbf70e63d68a53dd1d30cab0590c1a7315c6183d2a0a216bb731badc'
DTB='7aa5cee0b12b462ae85f3a7405096b428fc087c96f7650fabfe949a99c93f05d'
MODULES=set('boot_watch.ko flamelog.ko ftm5.ko i2c-qcom-geni.ko max1720x_battery.ko pm8941-pwrkey.ko qcom_tsens.ko rtc-pm8xxx.ko'.split())
def parse_image(data):
 assert 4096<=len(data)<=67108864
 f=io.BytesIO(data);header=f.read(4096)
 u=lambda i:int.from_bytes(header[i:i+4],'little')
 assert header[:8]==b'ANDROID!' and u(36)==4096 and u(40)==2 and u(1644)==1660
 assert (u(12),u(20),int.from_bytes(header[1652:1660],'little'))==(0x10008000,0x11000000,0x11f00000)
 parts=[];dig=hashlib.sha1();offsets=[]
 for field in [8,16,24,1632,1648]:
  length=u(field);offsets.append(f.tell());part=f.read(length);assert len(part)==length
  dig.update(part);dig.update(length.to_bytes(4,'little'));parts.append(part)
  pad=f.read((-length)%4096);assert len(pad)==(-length)%4096 and pad==bytes(len(pad))
 assert not f.read(1) and header[576:596]==dig.digest()
 return header,parts,offsets
def walk_cpio(raw):
 f=io.BytesIO(raw);rows={};order=[]
 while True:
  st=f.tell();hd=f.read(110);assert len(hd)==110 and hd[:6]==b'070701'
  size=int(hd[54:62],16);namesz=int(hd[94:102],16);assert 0<namesz<=4096 and size<=32*1024**2
  n=f.read(namesz);assert len(n)==namesz and n[-1:]==b'\0'
  n=n[:-1].decode();assert n not in rows
  np=f.read((-f.tell())%4);assert not any(np)
  b=f.read(size);assert len(b)==size
  dp=f.read((-f.tell())%4);assert not any(dp)
  rows[n]=(hd[:54]+hd[62:],b,raw[st:f.tell()]);order.append(n)
  if n=='TRAILER!!!':assert size==0 and not any(f.read());return rows,order
def elf_vermagic(b):
 assert b[:6]==b'\x7fELF\x02\x01' and int.from_bytes(b[16:18],'little')==1 and int.from_bytes(b[18:20],'little')==183
 num=int.from_bytes(b[60:62],'little');index=int.from_bytes(b[62:64],'little');count=int.from_bytes(b[58:60],'little');off=int.from_bytes(b[40:48],'little')
 assert 0<=index<num and count>=64 and off+num*count<=len(b)
 def sec(k):
  q=off+k*count;s=b[q:q+count];x=int.from_bytes(s[24:32],'little');n=int.from_bytes(s[32:40],'little')
  if int.from_bytes(s[4:8],'little')==8:return int.from_bytes(s[:4],'little'),b''
  assert x+n<=len(b);return int.from_bytes(s[:4],'little'),b[x:x+n]
 names=sec(index)[1];meta=[v for n,v in map(sec,range(num)) if names[n:].split(b'\0')[0]==b'.modinfo'];assert len(meta)==1
 magic=[x[9:].decode() for x in meta[0].split(b'\0') if x.startswith(b'vermagic=')];assert len(magic)==1
 return magic[0].split()
def verify_pair(original,candidate,expected_kernel,expected_raw,expected_dtb,mods,release):
 oh,op,oo=parse_image(original);h,p,offsets=parse_image(candidate)
 mutable=set(range(8,12))|set(range(16,20))|set(range(576,596))
 assert all(oh[i]==h[i] for i in range(4096) if i not in mutable),'boot header other than kernel/ram sizes and image ID changed'
 assert h[64:576]==oh[64:576] and h[608:1632]==oh[608:1632]
 assert p[2:5]==op[2:5] and p[4]==expected_dtb and not any(p[2:4])
 assert p[0]==expected_kernel
 assert gzip.decompress(p[0])==expected_raw and expected_raw[56:60]==b'ARMd' and b'Linux version '+release.encode()+b' ' in expected_raw
 assert set(mods)==MODULES
 x,xo=walk_cpio(gzip.decompress(op[1]));y,yo=walk_cpio(gzip.decompress(p[1]))
 assert xo==yo and len(xo)==17
 changed=0
 for name in xo:
  leaf=Path(name).name;before,after=x[name],y[name]
  if name=='drivers/'+leaf and leaf in MODULES:
   assert before[0]==after[0] and after[1]==mods[leaf]
   av=elf_vermagic(after[1]);bv=elf_vermagic(before[1])
   assert av==[release]+bv[1:] and bv[0]!=release
   changed+=1
  else:
   assert before[2]==after[2],name
 assert changed==8
 return {'release':release,'ram_sha256':H(candidate),'loader_sha256':LOADER,'kernel_sha256':H(p[0]),'dtb_sha256':H(p[4]),'boot_id':h[576:596].hex(),'section_offsets':offsets,'unchanged_nonmodule_cpio_records':len(xo)-changed,'matched_updated_modules':changed,'original_cmdline':True,'padding_and_id_verified':True}
def main():
 ap=argparse.ArgumentParser(description=__doc__)
 for n in ('base-kit','kit','out','ext'):ap.add_argument('--'+n,type=Path,required=True)
 ap.add_argument('--release',required=True);a=ap.parse_args()
 old=(a.base_kit/'2-ram.img').read_bytes();now=(a.kit/'2-ram.img').read_bytes()
 loader=(a.kit/'1-loader.img').read_bytes()
 assert H(old)==ORIGINAL and H(loader)==LOADER and loader==(a.base_kit/'1-loader.img').read_bytes()
 assert (a.out/'include/config/kernel.release').read_text().strip()==a.release and a.release.endswith('-f25-r7') and 'camssc-r2' not in a.release
 b=a.out/'arch/arm64/boot';dt=(b/'dts/qcom/sm8150-google-flame.dtb').read_bytes();assert H(dt)==DTB
 files=list(a.ext.rglob('*.ko'));assert len(files)==8 and {p.name for p in files}==MODULES
 mods={p.name:p.read_bytes() for p in files}
 actual=verify_pair(old,now,(b/'Image.gz').read_bytes(),(b/'Image').read_bytes(),dt,mods,a.release)
 sums=dict(x.split(None,1)[::-1] for x in (a.kit/'SHA256SUMS').read_text().splitlines())
 assert sums=={'1-loader.img':LOADER,'2-ram.img':H(now)}
 print(json.dumps(actual,indent=2))
if __name__=='__main__':main()

