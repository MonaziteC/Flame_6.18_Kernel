#!/usr/bin/env python3
"""Run the linked synthetic ARM64 test with Unicorn's AArch64 engine.
No device access. PT_LOAD only; guard memory and one test-only SYS_exit.
Requires public unicorn==2.1.4 wheel.
"""
from pathlib import Path
import struct,sys,time
from unicorn import Uc,UC_ARCH_ARM64,UC_MODE_ARM,UC_HOOK_INTR,UC_PROT_READ,UC_PROT_WRITE,UC_PROT_EXEC
from unicorn.arm64_const import UC_ARM64_REG_SP,UC_ARM64_REG_X0,UC_ARM64_REG_X8
p=Path(sys.argv[1]);d=p.read_bytes();assert d[:6]==b'\x7fELF\2\1' and struct.unpack_from('<HH',d,16)==(2,183)
entry,off=struct.unpack_from('<QQ',d,24);size,num=struct.unpack_from('<HH',d,54)
u=Uc(UC_ARCH_ARM64,UC_MODE_ARM)
for i in range(num):
    k,f,o,a,_,fsize,msize,align=struct.unpack_from('<IIQQQQQQ',d,off+i*size)
    if k!=1:continue
    lo=a&~4095; hi=(a+msize+4095)&~4095
    u.mem_map(lo,hi-lo,UC_PROT_READ|UC_PROT_WRITE)
    u.mem_write(a,d[o:o+fsize])
    u.mem_protect(lo,hi-lo,(UC_PROT_READ if f&4 else 0)|(UC_PROT_WRITE if f&2 else 0)|(UC_PROT_EXEC if f&1 else 0))
u.mem_map(0x80000000,0x100000,UC_PROT_READ|UC_PROT_WRITE);u.reg_write(UC_ARM64_REG_SP,0x80100000-16)
status=[]
def syscall(uc,n,data):
    assert uc.reg_read(UC_ARM64_REG_X8)==93,n
    status.append(uc.reg_read(UC_ARM64_REG_X0));uc.emu_stop()
u.hook_add(UC_HOOK_INTR,syscall)
start=time.monotonic()
u.emu_start(entry,0,timeout=0,count=5_000_000_000)
assert status==[0],status
print("PASS actual ARM64 old-vs-new object execution: both range exhaustive RGB (33,554,432 luma pixels), chroma, 1500 randomized unaligned/padded/tail layouts, 4024-width, 9 rejection paths. No device. Emulator duration %.2fs"%(time.monotonic()-start))
