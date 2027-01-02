from pathlib import Path as P
import struct,re,subprocess
symbols={l.split()[1]:int(l.split()[0],16) for l in open('kernel/Module.symvers')}
for f in P('h3kit/Flame-R16C2/modules').glob('*.ko'):
 elf=f.read_bytes(); sections=subprocess.check_output(['readelf','-SW',f],text=True)
 start,size=map(lambda x:int(x,16),re.search(r'__versions\s+PROGBITS\s+\w+\s+(\w+)\s+(\w+)',sections).groups())
 mismatch={}
 for crc,s in struct.iter_unpack('<Q56s',elf[start:start+size]):
  n=s.split(b'\0')[0].decode()
  if crc!=symbols.get(n):mismatch[n]=crc
 print(f.name,size//64,len(mismatch),list(mismatch)[:6])
 assert not mismatch
