"""Check all arm64 modversions against the original Module.symvers. Not vermagic approval."""
import struct,sys,subprocess,re
from pathlib import Path
def check(sym,folder):
    pins={p[1]:int(p[0],16) for p in map(str.split,sym.read_text().splitlines())}
    for name in ('core','dec','enc'):
        ko=folder/f'venus-{name}.ko'
        data=ko.read_bytes()
        if data[:6]!=b'\x7fELF\x02\x01' or data[16:20]!=bytes([1,0,183,0]):raise ValueError('ELF')
        sec=subprocess.check_output(['readelf','-SW',ko],text=True)
        m=re.search(r'\]\s+__versions\s+PROGBITS\s+\w+\s+(\w+)\s+(\w+)',sec)
        start,size=[int(x,16) for x in m.groups()]
        if not size or size%64 or start+size>len(data):raise ValueError('versions')
        for crc,raw in struct.iter_unpack('<Q56s',data[start:start+size]):
            key=raw.split(b'\0')[0].decode()
            if pins.get(key)!=crc:raise ValueError((name,key,crc,pins.get(key)))
        print(name,size//64,'CRC matches',re.search(rb'vermagic=([^\0]+)',data)[1].decode())
if __name__=='__main__':check(*map(Path,sys.argv[1:]))
