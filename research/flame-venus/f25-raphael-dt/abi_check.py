#!/usr/bin/env python3
import hashlib,struct,sys
from pathlib import Path
out,mod=map(Path,sys.argv[1:])
raw=mod.read_bytes()
assert raw[:6]==b'\x7fELF\x02\x01'
h=struct.unpack_from('<16sHHIQQQIHHHHHH',raw)
assert h[1]==1 and h[2]==183 # ELF ET_REL/AArch64
shoff,shentsize,shnum,shstrndx=h[6],h[11],h[12],h[13]
assert shentsize==64
slist=[struct.unpack_from('<IIQQQQIIQQ',raw,shoff+i*64) for i in range(shnum)]
def body(s): return raw[s[4]:s[4]+s[5]]
names=body(slist[shstrndx]); sections={names[s[0]:names.index(0,s[0])].decode():body(s) for s in slist}
release=(out/'include/config/kernel.release').read_text().strip()
assert any(x.startswith(('vermagic='+release+' ').encode()) for x in sections['.modinfo'].split(b'\0'))
assert b'depends=\0' in sections['.modinfo'] and '.BTF' in sections and '.BTF.base' in sections
syms={n:int(crc,0) for crc,n,*_ in (l.split() for l in (out/'Module.symvers').read_text().splitlines())}
records={n.split(b'\0')[0].decode():crc for crc,n in struct.iter_unpack('<Q56s',sections['__versions'])}
assert len(records)>0
assert all(syms.get(n)==crc for n,crc in records.items()),[(n,crc,syms.get(n)) for n,crc in records.items() if syms.get(n)!=crc]
print(f"PASS AArch64 relocatable; {len(records)} CRCs true R7; exact vermagic {release}; BTF + BTF.base; no module dependency; SHA256 {hashlib.sha256(raw).hexdigest()}")
print("CRC records:",", ".join(sorted(records)))
