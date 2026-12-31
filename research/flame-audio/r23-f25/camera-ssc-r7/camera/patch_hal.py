#!/usr/bin/env python3
"""R7 exact R6 HAL repair, only modifies static size constructor,
static metadata allocation and the video template's single real AE FPS pair.
No new code import and no copied proprietary material in this source."""
from pathlib import Path
import sys,struct,hashlib
SHA6='2e6bee2167cb07daaaa15057702a57552f8736d9b8495a46e7d3cb7d34695ed4'
OLD=[(320,240),(640,480),(1280,720),(1280,960),(1600,1200),(1920,1080)]
ADD=[(800,600),(960,720),(1024,768),(1440,1080),(1920,1440),(960,540),(1024,576),(1600,900)]
SIZES=OLD+ADD
# Vaddr of the old R-only end is also the file insertion offset; insertion
# shifts file offsets only, never a single existing loaded virtual address.
CUT=0x42d60
GAP=0x4000
DATA=CUT
U=lambda b,p:struct.unpack_from('<I',b,p)[0]
Q=lambda b,p:struct.unpack_from('<Q',b,p)[0]
def movz(rd,imm): assert 0<=imm<65536; return 0x52800000|(imm<<5)|rd
def add(rd,rn,imm): assert 0<=imm<4096; return 0x91000000|(imm<<10)|(rn<<5)|rd
def adr(rd,pc,dest):
 d=dest-pc; assert -(1<<20)<=d<(1<<20)
 d&=(1<<21)-1
 return 0x10000000|((d&3)<<29)|((d>>2)<<5)|rd
def bl(pc,dest):
 d=dest-pc; assert d%4==0 and -(1<<27)<=d<(1<<27)
 return 0x94000000|((d//4)&0x3ffffff)
def patch(b):
 assert hashlib.sha256(b).hexdigest()==SHA6
 assert b[:6]==b'\x7fELF\x02\x01' and struct.unpack_from('<H',b,18)[0]==183
 assert struct.unpack_from('<12I',b,0x2b3c8)==sum((tuple(x) for x in OLD),())
 n=len(SIZES)*8
 payload=struct.pack('<%dI'%(2*len(SIZES)),*sum((tuple(x) for x in SIZES),()))
 assert len(payload)==n and n<4096
 # vector storage begin/end/cap set to one correctly sized allocation; route
 # one memcpy through the exact existing PLT; unchanged destructor register.
 instructions={
  0x4faf0:(0x52800600,movz(0,n)),
  0x4fb00:(0xd503201f,0xf9000260), # str x0,[x19]
  0x4fb04:(0x10edc628,adr(1,0x4fb04,DATA)),
  0x4fb08:(0x9100c009,add(9,0,n)),
  0x4fb0c:(0xad400500,0xa900a669), # stp x9,x9,[x19,#8]
  0x4fb10:(0x3dc00902,movz(2,n)),
  0x4fb14:(0xf9000260,bl(0x4fb14,0xdaad0)),
  0x4fb20:(0x3d800802,0xd503201f),
  0x4fb28:(0xad000400,0xd503201f),
  0x4fb34:(0xa900a669,0xd503201f),
  0x48548:(0x52808002,movz(2,4096)), # static metadata data capacity
  0x4c290:(0x91002102,add(2,8,0)), # prior R5 fixed one pair [18,18]
 }
 v=bytearray(b)
 for va,(old,new) in instructions.items():
  off=va-0x4000
  assert U(v,off)==old,(hex(va),hex(U(v,off)))
  struct.pack_into('<I',v,off,new)
 phoff=Q(b,32);shoff=Q(b,40)
 phsz,phnum,shsz,shnum=struct.unpack_from('<HHHH',b,54)
 assert (phoff,phsz,phnum,shsz,shnum)==(64,56,11,64,29)
 assert shoff>=CUT
 struct.pack_into('<Q',v,40,shoff+GAP)
 first=0
 for i in range(phnum):
  p=phoff+i*phsz
  typ,flags,off,va,pa,fs,ms,align=struct.unpack_from('<II6Q',b,p)
  if off>=CUT:
   struct.pack_into('<Q',v,p+8,off+GAP)
  if typ==1 and off==0:
   assert flags==4 and va==0 and fs==ms==CUT and align==GAP
   struct.pack_into('<Q',v,p+32,fs+n)
   struct.pack_into('<Q',v,p+40,ms+n)
   first+=1
 assert first==1
 for i in range(shnum):
  p=shoff+i*shsz
  off=Q(b,p+24)
  if off>=CUT:struct.pack_into('<Q',v,p+24,off+GAP)
 out=bytes(v[:CUT])+payload.ljust(GAP,b'\0')+bytes(v[CUT:])
 # Verify reverse-normalization changes only the audited words and inserted
 # table/file-offset metadata; all code/data not enumerated remain untouched.
 u=bytearray(out[:CUT]+out[CUT+GAP:])
 struct.pack_into('<Q',u,40,shoff)
 for i in range(phnum):
  p=phoff+i*phsz;u[p:p+phsz]=b[p:p+phsz]
 for i in range(shnum):
  p=shoff+i*shsz;u[p:p+shsz]=b[p:p+shsz]
 for va,(old,new) in instructions.items():struct.pack_into('<I',u,va-0x4000,old)
 assert bytes(u)==b
 assert out[DATA:DATA+n]==payload
 return out
if __name__=='__main__':
 src,dst=map(Path,sys.argv[1:])
 assert src.resolve()!=dst.resolve() and not dst.exists()
 data=patch(src.read_bytes())
 dst.write_bytes(data)
 print('R7 HAL SHA256',hashlib.sha256(data).hexdigest(),'bytes',len(data))
