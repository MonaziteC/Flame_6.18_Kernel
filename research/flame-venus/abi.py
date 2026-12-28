"""Usage: python3 abi.py KERNEL_OUT EXTERNAL_MODULE_DIR (requires pyelftools)."""
import struct, sys
from pathlib import Path
from elftools.elf.elffile import ELFFile
out, mod = map(Path,sys.argv[1:])
release = (out/'include/config/kernel.release').read_text().strip()
symbols = {}
for f in (out/'Module.symvers',mod/'Module.symvers'):
    for line in f.read_text().splitlines():
        crc,name,*_ = line.split()
        symbols[name] = int(crc,0)
for name in ['venus-core','venus-dec','venus-enc']:
    with (mod/(name+'.ko')).open('rb') as fp:
        elf = ELFFile(fp)
        assert elf.header.e_machine == 'EM_AARCH64'
        info = elf.get_section_by_name('.modinfo').data().split(b'\0')
        assert any(x.startswith(('vermagic='+release+' ').encode()) for x in info)
        data = elf.get_section_by_name('__versions').data()
        assert data and len(data)%64 == 0
        for crc,sym in struct.iter_unpack('<Q56s',data):
            sym = sym.split(b'\0')[0].decode()
            assert symbols.get(sym) == crc, (name,sym)
        print(name,release,len(data)//64,'CRC OK')
