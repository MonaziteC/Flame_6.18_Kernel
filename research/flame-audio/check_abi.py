"""Verify the exact ramdisk module references against a freshly linked ACK."""
import io,struct,gzip,sys,pathlib
from elftools.elf.elffile import ELFFile
P=pathlib.Path
out=P(sys.argv[1])
rel=(out/'include/config/kernel.release').read_text().strip()
vs={line.split()[1]:int(line.split()[0],0) for line in (out/'vmlinux.symvers').read_text().splitlines() if line.strip()}
def files(r):
 i=0
 while True:
  assert r[i:i+6]==b'070701'
  sizes=[int(r[i+6+8*j:i+14+8*j],16) for j in range(13)]
  n=sizes[11];k=sizes[6]; i+=110
  name=r[i:i+n-1].decode()
  if name=='TRAILER!!!':return
  i=(i+n+3)&~3
  yield name,r[i:i+k]
  i=(i+k+3)&~3
bad=[]; count=nm=0
for fn,raw in files(gzip.decompress(P(sys.argv[2]).read_bytes())):
 if not fn.endswith('.ko'):continue
 elf=ELFFile(io.BytesIO(raw));assert elf.header.e_machine=='EM_AARCH64'
 info=elf.get_section_by_name('.modinfo').data().split(b'\0')
 magic=next(x.decode() for x in info if x.startswith(b'vermagic='));assert magic.split(' ')[0]=='vermagic='+rel,(fn,magic,rel)
 data=elf.get_section_by_name('__versions').data();assert len(data)>0 and len(data)%64==0
 errs=[]
 for off in range(0,len(data),64):
  crc,name=struct.unpack_from('<Q56s',data,off);name=name.split(b'\0')[0].decode()
  if vs.get(name)!=crc: errs.append((name,hex(crc),hex(vs.get(name,-1))))
  count+=1
 nm+=1;bad.extend(errs); print(fn,len(data)//64,'versioned references, mismatches:',len(errs),errs[:4])
print(magic);print('modules',nm,'references',count,'bad',len(bad))
assert nm==8 and not bad
