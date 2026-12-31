#!/usr/bin/env python3
from pathlib import Path
import hashlib,struct,sys,subprocess
from patch_hal import SIZES,OLD,patch
from unicorn import Uc,UC_ARCH_ARM64,UC_MODE_ARM,UC_HOOK_CODE
from unicorn.arm64_const import *
P=Path;old=P(sys.argv[1]);new=P(sys.argv[2])
assert patch(old.read_bytes())==new.read_bytes()
a=old.read_bytes();b=new.read_bytes()
def rd(f,*args):return subprocess.check_output(['readelf','-W',*args,f],text=True)
# All dynsym entries include same values/sizes/names, all actual dynamic
# relocations & versions remain identical (ignore text headings wrapping).
for opts in [('--dyn-syms',),('-d',),('-V',),('-r',)]:
 x,y=rd(old,*opts),rd(new,*opts)
 # file offsets in headings only; entries incl Virtual addresses identical.
 import re
 strip=lambda s:re.sub(r'contains \d+ entries:','contains entries:',re.sub(r' at offset 0x[0-9a-f]+',' at offset <file>',s))
 assert strip(x)==strip(y),opts
print('ELF symbol values/sizes, dependencies, SONAME, all relocations and versions identical')
# Emulate the exact ARM64 constructor and video-template instruction blocks.
# PLT boundaries are mocked to capture calls, not the instructions under test.
BASE=0x10000000
HEAP=0x30000000
STACK=0x40000000
DUMMY=0x30010000
CANARY=0x6a6a5a5a
def machine(blob):
 m=Uc(UC_ARCH_ARM64,UC_MODE_ARM)
 m.mem_map(BASE,0x100000)
 phoff=struct.unpack_from('<Q',blob,32)[0]
 ps,pn=struct.unpack_from('<HH',blob,54)
 seg=[]
 for i in range(pn):
  typ,flags,offset,va,pa,fs,ms,al=struct.unpack_from('<II6Q',blob,phoff+i*ps)
  if typ!=1:continue
  assert (offset-va)%al==0 and fs<=ms and not (flags&1 and flags&2)
  m.mem_write(BASE+va,blob[offset:offset+fs])
  seg.append((va,va+ms,flags))
 assert all(seg[k][1]<=seg[k+1][0] for k in range(len(seg)-1))
 m.mem_map(HEAP,0x20000);m.mem_map(STACK,0x10000)
 m.reg_write(UC_ARM64_REG_SP,STACK+0x8000)
 return m
def check_ctor(blob,expected):
 m=machine(blob);calls=[]
 def hook(m,pc,size,user):
  va=pc-BASE
  X=lambda n:m.reg_read(n)
  if va==0xda900:
   n=X(UC_ARM64_REG_X0);assert n==len(expected)*8
   assert bytes(m.mem_read(BASE+0xe8b40,24))==bytes(24)
   m.mem_write(HEAP,b'\xa5'*(n+32));m.reg_write(UC_ARM64_REG_X0,HEAP);calls.append('new')
  elif va==0xdaad0:
   dst,src,n=(X(g) for g in (UC_ARM64_REG_X0,UC_ARM64_REG_X1,UC_ARM64_REG_X2))
   assert dst==HEAP and src==BASE+0x42d60 and n==len(expected)*8
   m.mem_write(dst,bytes(m.mem_read(src,n)));calls.append('memcpy')
  elif va==0xda740:
   assert X(UC_ARM64_REG_X0)==BASE+0x4c380 and X(UC_ARM64_REG_X1)==BASE+0xe8b40 and X(UC_ARM64_REG_X2)==BASE+0xe1650
   calls.append('atexit')
  else:return
  m.reg_write(UC_ARM64_REG_PC,X(UC_ARM64_REG_LR))
 m.hook_add(UC_HOOK_CODE,hook)
 # begin in original constructor after prologue (this block is stack independent)
 m.emu_start(BASE+0x4faec,BASE+0x4fb3c,count=1000)
 begin,end,cap=struct.unpack('<QQQ',bytes(m.mem_read(BASE+0xe8b40,24)))
 assert (begin,end,cap)==(HEAP,HEAP+len(expected)*8,HEAP+len(expected)*8)
 assert list(struct.iter_unpack('<II',bytes(m.mem_read(begin,end-begin))))==expected
 assert m.mem_read(end,32)==b'\xa5'*32
 assert calls==(['new','memcpy','atexit'] if len(expected)>len(OLD) else ['new','atexit'])
 print('ARM64 actual constructor PASS',len(expected),'size pairs; allocation and canary intact')
 return expected
def check_video(blob,expect):
 m=machine(blob)
 m.mem_write(HEAP,struct.pack('<4i',18,18,CANARY,CANARY+1))
 m.mem_write(STACK+0x8000+0x18,struct.pack('<Q',HEAP))
 m.reg_write(UC_ARM64_REG_X20,DUMMY)
 results=[]
 def hook(m,pc,size,user):
  if pc!=BASE+0xdad20:return
  X=lambda n:m.reg_read(n)
  assert X(UC_ARM64_REG_X0)==DUMMY and X(UC_ARM64_REG_X1)==0x10005 and X(UC_ARM64_REG_X3)==2 and X(UC_ARM64_REG_X4)==4
  results.append(struct.unpack('<ii',bytes(m.mem_read(X(UC_ARM64_REG_X2),8))))
  m.reg_write(UC_ARM64_REG_PC,X(UC_ARM64_REG_LR))
 m.hook_add(UC_HOOK_CODE,hook)
 m.emu_start(BASE+0x4c288,BASE+0x4c2a8,count=100)
 assert results==[expect],results
 print('ARM64 actual VIDEO fps pair',results[0])
def check_cap(blob,cap):
 m=machine(blob)
 m.emu_start(BASE+0x48544,BASE+0x4854c,count=8)
 assert m.reg_read(UC_ARM64_REG_X1)==64 and m.reg_read(UC_ARM64_REG_X2)==cap
 print('ARM64 static metadata capacity',cap)
check_ctor(a,OLD); check_ctor(b,SIZES)
check_video(a,(CANARY,CANARY+1)); check_video(b,(18,18))
check_cap(a,1024);check_cap(b,4096)
# Exact published set. The existing CameraCapabilities::initializeStreamConfigurations()
# inserts the full source and loops these sizes for each of PRIVATE/YUV/JPEG.
full=(4024,3024)
sizes=sorted(set(SIZES+[full]))
for w,h in sizes:
 assert w>0 and h>0 and (w|h)&1==0 and w<=full[0] and h<=full[1]
assert (1024,768) in sizes
streams=[(f,w,h,0) for w,h in sizes for f in (35,34,33)]
minframes=[(f,w,h,54437000) for w,h in sizes for f in (35,34,33)]
stall=[(33,w,h,54437000) for w,h in sizes]
assert len(streams)==len(minframes)==3*len(sizes) and len(stall)==len(sizes)
# Accounting bound from previous real metadata dump: 1888 bytes (including
# framework-added tags) + 8 * delta per size (3*(4*4+4*8)+4*8 =176).
extra=176*(len(sizes)-7)
assert 1888+extra<=4096
print('Published stream set from tested vector: ',len(sizes), 'sizes;',len(streams),'formats/dimensions; data bound',1888+extra,'<4096')
# Exercise actual supportsStream/FlamePostProcessor::configure machine code.
# Device Camera / allocator operations remain unavailable; provide a vector
# built from the tested constructor precisely as the unchanged generator does.
m=machine(b)
obj=HEAP+0x400
arr=HEAP+0x1000
entries=b''.join(struct.pack('<IIi4xqq',w,h,f,54437000,54437000)
                 for w,h in sizes for f in (35,34,33))
m.mem_write(arr,entries)
m.mem_write(obj+0x50,struct.pack('<QQQ',arr,arr+len(entries),arr+len(entries)))
stop=BASE+0xf0000
def gate_hook(m,pc,size,user):
 def X(reg):return m.reg_read(reg)
 if pc==BASE+0xdaa50:
  m.reg_write(UC_ARM64_REG_X0,int(m.mem_read(X(UC_ARM64_REG_X0),8)==m.mem_read(X(UC_ARM64_REG_X1),8)))
 elif pc==BASE+0xdaa60:
  m.reg_write(UC_ARM64_REG_X0,int(m.mem_read(X(UC_ARM64_REG_X0),16)==m.mem_read(X(UC_ARM64_REG_X1),16)))
 elif pc==BASE+0xdbf90:
  # empty StreamFormats maps in both synthetic StreamConfiguration objects
  pass
 else:return
 m.reg_write(UC_ARM64_REG_PC,X(UC_ARM64_REG_LR))
m.hook_add(UC_HOOK_CODE,gate_hook)
def invoke(va,*args):
 for reg,val in zip((UC_ARM64_REG_X0,UC_ARM64_REG_X1,UC_ARM64_REG_X2),args):m.reg_write(reg,val)
 m.reg_write(UC_ARM64_REG_LR,stop)
 m.reg_write(UC_ARM64_REG_SP,STACK+0x8000)
 m.emu_start(BASE+va,stop,count=10000)
 v=m.reg_read(UC_ARM64_REG_X0)&0xffffffff
 return v-(1<<32) if v&0x80000000 else v
for w,h in sizes:
 for f in (35,34,33):assert invoke(0x4b90c,obj,f,w|(h<<32))==1
assert invoke(0x4b90c,obj,32,1024|(768<<32))==0 # RAW16 not fabricated
assert invoke(0x4b90c,obj,34,1023|(768<<32))==0
print('Actual ARM64 supportsStream passed all 45 generated tuples, invalid RAW/size rejected')
source=HEAP+0x5000;output=HEAP+0x5100;pp=HEAP+0x6000
def cfg(addr,w,h,fourcc,stride):
 m.mem_write(addr,b'\0'*96)
 m.mem_write(addr,bytes(m.mem_read(BASE+fourcc,16)))
 m.mem_write(addr+16,struct.pack('<III',w,h,stride))
cfg(source,4024,3024,0x2c780,4032)
for w,h in sizes:
 for pixelFormat in (0x2c780,0x2c790):
  cfg(output,w,h,pixelFormat,w)
  assert invoke(0x63c4c,pp,source,output)==0,(w,h,pixelFormat)
  assert bytes(m.mem_read(pp+0x80+16,8))==struct.pack('<II',w,h)
for w,h in [(1023,768),(0,720),(4096,3024),(1024,3025)]:
 cfg(output,w,h,0x2c780,w)
 assert invoke(0x63c4c,pp,source,output)==-22
cfg(source,4024,3024,0x2c780,4000);cfg(output,1024,768,0x2c780,1024)
assert invoke(0x63c4c,pp,source,output)==-22
print('Actual ARM64 postprocessor configure accepted all actual NV12/JPEG sizes (empty map dependencies mocked); invalid dimensions/stride rejected')
