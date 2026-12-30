#!/usr/bin/env python3
"""Independent container/CPI0 reconstruction, replacing exactly 8 rebuilt boot modules."""
import gzip,hashlib,json,os,shutil,struct,subprocess
from pathlib import Path as P
X=P(os.environ.get('FLAME_WORK_ROOT', str(P(__file__).resolve().parent))).resolve()
O=X/'out'; old=P(os.environ['FLAME_OLD_KIT'])
old_verify=P(os.environ['FLAME_OLD_LAYOUT']); release=X/'release'; layout=X/'layout-verification'
def sha(data):return hashlib.sha256(data).hexdigest()
def digest(p):return hashlib.file_digest(p.open('rb'),'sha256').hexdigest()
def pad(n,a=4096):return (n+a-1)&~(a-1)
def bootid(parts):
 h=hashlib.sha1()
 for p in parts:h.update(p);h.update(struct.pack('<I',len(p)))
 return h.digest()
def unpack(x):
 u=lambda p:struct.unpack_from('<I',x,p)[0]
 assert x[:8]==b'ANDROID!' and (u(36),u(40),u(1644))==(4096,2,1660)
 assert (u(12),u(20),struct.unpack_from('<Q',x,1652)[0])==(0x10008000,0x11000000,0x11f00000)
 o=4096;parts=[]
 for at in (8,16,24,1632,1648):
  n=u(at);end=o+pad(n)
  assert end<=len(x) and not any(x[o+n:end]);parts.append(x[o:o+n]);o=end
 assert o==len(x) and x[576:596]==bootid(parts)
 return parts
def cpio(data):
 i=0;entries=[]
 while data[i:i+6]==b'070701':
  start=i;hdr=data[i:i+110];a=[int(hdr[6+j*8:14+j*8],16) for j in range(13)]
  size,n=a[6],a[11];assert n and i+110+n<=len(data)
  name=data[i+110:i+110+n];assert name.endswith(b'\0') and name.count(b'\0')==1
  name=name[:-1].decode('ascii');d=pad(i+110+n,4);end=pad(d+size,4)
  assert end<=len(data) and not any(data[i+110+n:d]) and not any(data[d+size:end])
  assert a[12]==0
  entries.append(dict(name=name,hdr=hdr,prefix=data[i+110:d],data=data[d:d+size],suffix=data[d+size:end],raw=data[start:end],fields=a))
  i=end
  if name=='TRAILER!!!':
   assert not any(data[i:]);break
 assert entries and entries[-1]['name']=='TRAILER!!!' and len({e['name'] for e in entries})==len(entries)
 return entries
# The old candidate was already delivered and booted. Do not invent stage1 or PID1.
assert (X/'module-build-end.txt').read_text().startswith('MODULES_AND_ABI_PASS ')
abi=json.loads((X/'module-abi-evidence.json').read_text())
assert len([m for m in abi['modules'] if m['kind']=='ram_boot'])==8
mods={P(m['module']).name:(X/m['module'],m['sha256']) for m in abi['modules'] if m['kind']=='ram_boot'}
assert len(mods)==8 and abi['release']=='6.18.39-4k-g3dd93d5f1d92-dirty-ashmem-rust'
for p,h in mods.values():assert digest(p)==h
loader=(old/'kit/1-loader.img').read_bytes()
ram_old=(old/'kit/2-ram.img').read_bytes()
assert sha(loader)=='0d59ef26bbf70e63d68a53dd1d30cab0590c1a7315c6183d2a0a216bb731badc'
assert sha(ram_old)=='20b75d30a931820d57055653b9947dccae34365a3579352e49d65e73703cae90'
parts=unpack(ram_old)
assert not parts[2] and not parts[3]
assert sha(parts[1])=='a443971b11c758ff10c6abff660d82165e8fbc74f3a3a223744b3f1e8cdaa0b1'
assert sha(parts[4])=='738ea66cf0687b6d394ef22e7ea2326b41284675d478a6df3059b03680e43397'
original=cpio(gzip.decompress(parts[1]));new_bytes=[];changes={}
for entry in original:
 name=entry['name']
 if name.startswith('drivers/') and name.endswith('.ko'):
  b=P(name).name;assert b in mods and entry['fields'][4]==1
  p,h=mods[b]
  data=p.read_bytes();hdr=entry['hdr'];size=f'{len(data):08x}'.encode()
  # newc c_filesize is hex field[6], exactly bytes 54..61. Other metadata preserved.
  hdr=hdr[:54]+size+hdr[62:]
  e=hdr+entry['prefix']+data+bytes(pad(len(data),4)-len(data))
  changes[name]=dict(old_sha256=sha(entry['data']),new_sha256=h,old_bytes=len(entry['data']),new_bytes=len(data))
  new_bytes.append(e)
 else:new_bytes.append(entry['raw'])
assert len(changes)==8 and {P(x).name for x in changes}==set(mods)
new_cpio=b''.join(new_bytes);new_cpio+=bytes(pad(len(new_cpio),512)-len(new_cpio))
reparse=cpio(new_cpio)
assert [e['name'] for e in reparse]==[e['name'] for e in original]
for a,b in zip(original,reparse):
 if a['name'] not in changes:assert a['raw']==b['raw'],a['name']
 else:
  assert a['hdr'][:54]+a['hdr'][62:]==b['hdr'][:54]+b['hdr'][62:] and a['prefix']==b['prefix']
  assert sha(b['data'])==changes[a['name']]['new_sha256']
new_rd=gzip.compress(new_cpio,compresslevel=9,mtime=0)
image=(O/'arch/arm64/boot/Image').read_bytes()
dt=(O/'arch/arm64/boot/dts/qcom/sm8150-google-flame.dtb').read_bytes()
assert len(image)>8*1024*1024 and image[56:60]==b'ARM\x64'
assert dt==parts[4]
newparts=[gzip.compress(image,compresslevel=9,mtime=0),new_rd,parts[2],parts[3],dt]
head=bytearray(ram_old[:4096])
for at,p in ((8,newparts[0]),(16,newparts[1]),(1648,newparts[4])):struct.pack_into('<I',head,at,len(p))
head[576:596]=bootid(newparts)
built=bytes(head)+b''.join(p+bytes(pad(len(p))-len(p)) for p in newparts)
assert len(built)<=64*1024**2 and unpack(built)==newparts
assert all(built[i]==ram_old[i] for i in range(4096) if not 8<=i<12 and not 16<=i<20 and not 576<=i<596 and not 1648<=i<1652)
assert gzip.decompress(unpack(built)[0])==image and gzip.decompress(unpack(built)[1])==new_cpio
kit=release/'kit';kit.mkdir(parents=True,exist_ok=False)
(kit/'1-loader.img').write_bytes(loader);(kit/'2-ram.img').write_bytes(built)
shutil.copy2(old/'kit/Probe.ps1',kit/'Probe.ps1');shutil.copy2(old/'01-Boot.cmd',release/'01-Boot.cmd')
(kit/'SHA256SUMS').write_text(sha(loader)+'  1-loader.img\n'+sha(built)+'  2-ram.img\n',encoding='ascii')
(kit/'README.md').write_text('# Flame V29 — F18 Coral native Rust ashmem engineering RAM candidate\nPixel 4 non-XL, unlocked slot b, paired vendor already installed. No vendor/system flash in this RAM kit. See README.zh-CN.txt. Early boot log boot-v29-*.log.\n')
# New verification tree reuses byte-preserved loader components; never alter old.
(layout/'stage1').mkdir(parents=True,exist_ok=False)
(layout/'artifacts').mkdir();(layout/'kernel/artifacts').mkdir(parents=True)
for n in ('loader.gz','loader.dtb'):shutil.copy2(old_verify/'stage1'/n,layout/'stage1'/n)
(layout/'artifacts/probe.dtb').write_bytes(dt);(layout/'ramdisk.gz').write_bytes(new_rd)
(layout/'kernel/artifacts/Image').symlink_to(O/'arch/arm64/boot/Image')
(layout/'kit').symlink_to(kit,target_is_directory=True)
repo=P(os.environ['FLAME_REPO'])
logs=release/'evidence';logs.mkdir()
for n,cmd in [('boot-layout.txt',['python3',str(repo/'probe/verify.py')]),('ram-kit-contract.txt',['python3',str(repo/'research/flame-diagnostic/verify_ram_kit.py'),'--version','29','--kit',str(kit)])]:
 r=subprocess.run(cmd,cwd=layout,text=True,capture_output=True,check=True)
 (logs/n).write_text(r.stdout+r.stderr)
record=dict(base_boot_sha256=sha(ram_old),loader_sha256=sha(loader),kernel_release=abi['release'],Image_sha256=sha(image),dtb_sha256=sha(dt),old_ramdisk_sha256=sha(parts[1]),new_ramdisk_sha256=sha(new_rd),boot_sha256=sha(built),boot_bytes=len(built),old_boot_id=ram_old[576:596].hex(),new_boot_id=built[576:596].hex(),cpio_entries=len(original),unchanged_non_module_records=len(original)-8,changed_modules=changes,cmdline_unchanged=True,system_vendor_unchanged=True,qemu='PENDING')
(logs/'BUILD.json').write_text(json.dumps(record,indent=2)+'\n')
shutil.copy2(X/'module-abi-evidence.json',logs/'MODULE-ABI.json')
for n in ('config-diff.txt','final-kernel-outputs.sha256','official-toolchain-archives.json','official-toolchain-blob-verifications.json','bindgen-source.json'):
 shutil.copy2(X/n,logs/n)
radio=P(os.environ['FLAME_UAPI_PROBE'])
for n in ('Test-FlameAshmemUapi.ps1','probe-a64','probe-a32'):
 shutil.copy2(radio/n,release/n)
assert digest(release/'probe-a64')=='5e9a486a275cf6c14ad41f9292b3ebb25b520177c6ca626417fdef91ca09020e'
assert digest(release/'probe-a32')=='ec254e9cffc60e863e848cce772caa1455f3ebad60974237cc65a0fd97ed1bf8'
shutil.copy2(old/'Collect-Camera-SSC.ps1',release/'Collect-Camera-SSC.ps1')
print(json.dumps(record,indent=2))
