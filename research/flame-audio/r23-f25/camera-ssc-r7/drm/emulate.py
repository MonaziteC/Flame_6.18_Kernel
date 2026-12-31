"""Execute real R5 and patched ARM64 library machine code at two ASLR bases.
No target device is contacted. Only libc/kernel metadata operations and the
sysfs uevent-reader boundary are modeled. The complete libdrm public loops,
actual process_device validation, platform probe/merge/free, and new helpers
execute in Unicorn AArch64, not translated Python versions.
"""
import errno, io, pathlib, re, stat, struct, sys
from unicorn import Uc, UC_ARCH_ARM64, UC_MODE_ARM, UC_HOOK_CODE, UC_PROT_READ, UC_PROT_WRITE, UC_PROT_EXEC
from unicorn.arm64_const import *
from elftools.elf.elffile import ELFFile
P=pathlib.Path
REG=[globals()['UC_ARM64_REG_X'+str(i)] for i in range(31)]
MASK=(1<<64)-1
STOP=0x7f000000
STACK=0x70000000
TLS=0x71000000
HEAP=0x72000000
ERR=TLS+0x100
DIRENT=TLS+0x200
DIR0=TLS+0x1000
DIR1=TLS+0x2000
OUT=TLS+0x3000
OLD_GETDEV=0x11180; OLD_GETDEVS=0x11ba0; OLD_GETDEV2=0x11a10
OPEN=0x19cf0; DEVICE=0x19d6c
DEFAULT=['.','..','card1','renderD128']
FALL=['.','..','card1','card1-DSI-1','renderD128','renderD','renderD128-junk','card','card1/evil','renderD-1','renderD129','renderD130','renderD131','card2','version','uevent']
def align(x,n=4096):return (x+n-1)&~(n-1)
def s32(x):return (x&0xffffffff)-(0x100000000 if x&0x80000000 else 0)
def ncmp(a,b):return (a>b)-(a<b)

class Fixture:
 def __init__(self,data,base,*,compiled,uid=10187,primary=0,secondary=0,deny_node=False,missing_bus=False,entries=None):
  self.data=data;self.base=base;self.compiled=compiled;self.uid=uid
  self.primary=primary;self.secondary=secondary;self.deny_node=deny_node;self.missing_bus=missing_bus
  self.entries=entries or {DIR0:DEFAULT,DIR1:FALL}
  self.positions={};self.trace=[];self.calls=[];self.probes=[];self.heap=HEAP;self.allocs=set();self.instruction_count=0
  self.m=Uc(UC_ARCH_ARM64,UC_MODE_ARM)
  pe=ELFFile(io.BytesIO(data));sy=pe.get_section_by_name('.dynsym')
  self.defs={q.name:q['st_value'] for q in sy.iter_symbols() if q['st_shndx']!='SHN_UNDEF' and q['st_value']}
  self.plt={}
  plt=pe.get_section_by_name('.plt')
  rel=pe.get_section_by_name('.rela.plt')
  for i,r in enumerate(rel.iter_relocations()):
   self.plt[plt['sh_addr']+32+i*16]=sy.get_symbol(r['r_info_sym']).name
  loads=[s for s in pe.iter_segments() if s['p_type']=='PT_LOAD']
  self.m.mem_map(base,0x30000)
  for s in loads:
   start=base+s['p_vaddr']; self.m.mem_write(start,s.data())
   self.m.mem_protect(start&~4095,align((start&4095)+s['p_memsz']),((UC_PROT_READ if s['p_flags']&4 else 0)|(UC_PROT_WRITE if s['p_flags']&2 else 0)|(UC_PROT_EXEC if s['p_flags']&1 else 0)))
  self.m.mem_map(STACK,0x20000);self.m.mem_map(TLS,0x10000);self.m.mem_map(HEAP,0x100000)
  self.m.mem_map(STOP,0x1000,UC_PROT_READ|UC_PROT_EXEC)
  self.m.reg_write(UC_ARM64_REG_TPIDR_EL0,TLS);self.put64(TLS+0x28,0x99182736455463a9)
  # Return from any emulated function through our sentinel.
  self.m.hook_add(UC_HOOK_CODE,self.hook)
 def reg(self,i):return self.m.reg_read(REG[i])
 def setreg(self,i,v):self.m.reg_write(REG[i],v&MASK)
 def get(self,a,n):return bytes(self.m.mem_read(a,n))
 def put(self,a,x):self.m.mem_write(a,x)
 def get64(self,a):return struct.unpack('<Q',self.get(a,8))[0]
 def get32(self,a):return struct.unpack('<I',self.get(a,4))[0]
 def put64(self,a,v):self.put(a,struct.pack('<Q',v&MASK))
 def put32(self,a,v):self.put(a,struct.pack('<I',v&0xffffffff))
 def cstr(self,a,limit=8192):
  if not a:raise AssertionError("NULL C string")
  s=bytearray()
  for i in range(limit):
   c=self.get(a+i,1)[0]
   if not c:return bytes(s)
   s.append(c)
  raise AssertionError('unterminated string')
 def alloc(self,n):
  assert 0<n<0x20000
  a=self.heap;self.heap=align(a+n,16);assert self.heap<HEAP+0x100000
  self.put(a,bytes(n));self.allocs.add(a);return a
 def dup(self,b):
  a=self.alloc(len(b)+1);self.put(a,b+b'\0');return a
 def ret(self,v):
  # Model caller-saved register clobber, not callee-saved x19-x28.
  for i in range(1,19):self.setreg(i,0xdead0000+i)
  self.setreg(0,v);self.m.reg_write(UC_ARM64_REG_PC,self.reg(30))
 def seterr(self,n):self.put32(ERR,n)
 def fail(self,n):self.seterr(n);self.ret(-1)
 def statbuf(self,dst,mode,rdev=0):
  # Bionic LP64 layout: mode@16, rdev@32, verified by the actual ELF.
  self.put(dst,bytes(128));self.put32(dst+16,mode);self.put64(dst+32,rdev)
 def hook(self,m,pc,size,_):
  self.instruction_count+=1
  if pc==STOP:
   m.emu_stop();return
  addr=pc-self.base
  if addr==0x11530:
   self.probes.append(self.cstr(self.reg(1)).decode())
  # Variadic snprintf and uevent-reader boundaries: real calling sites and
  # parser decisions execute, only synthetic external metadata is provided.
  if addr==0x109f0:
   a,n,cap,f,x,y=[self.reg(i) for i in range(6)]
   fmt=self.cstr(f)
   if fmt==b'%s/%s':r=self.cstr(x)+b'/'+self.cstr(y)
   elif fmt==b'/sys/dev/char/%d:%d/device/drm' or fmt==b'/sys/dev/char/%d:%d/device':r=fmt%(x&0xffffffff,y&0xffffffff)
   elif fmt==b'/sys/dev/char/%d:%d':r=fmt%(x&0xffffffff,y&0xffffffff)
   else:raise AssertionError(('unmodeled format',fmt))
   self.put(a,r[:n-1]+b'\0');self.ret(len(r));return
  if addr==0x11ec0:
   path=self.cstr(self.reg(0));key=self.cstr(self.reg(1))
   assert path in (b'/sys/dev/char/226:1/device',b'/sys/dev/char/226:128/device'),path
   if key==b'OF_COMPATIBLE_%u':key=key%(self.reg(2)&0xffffffff)
   fields={b'OF_FULLNAME':b'/synthetic/display',b'OF_COMPATIBLE_N':b'1',b'OF_COMPATIBLE_0':b'fixture,display'}
   val=fields.get(key) if not self.missing_bus else None
   self.ret(self.dup(val) if val is not None else 0);return
  name=self.plt.get(addr)
  if not name:return
  self.calls.append(name)
  if name in self.defs:
   self.m.reg_write(UC_ARM64_REG_PC,self.base+self.defs[name]);return
  a,b,c,d=[self.reg(i)for i in range(4)]
  if name=='opendir':
   path=self.cstr(a)
   assert path in (b'/dev/dri',b'/sys/class/drm')
   self.trace.append(('opendir',path.decode()))
   err=self.primary if path==b'/dev/dri' else self.secondary
   dr=DIR0 if path==b'/dev/dri' else DIR1
   if err:self.seterr(err);self.ret(0)
   else:self.positions[dr]=0;self.ret(dr)
  elif name=='geteuid':
   self.trace.append(('geteuid',self.uid))
   self.seterr(77) # deliberately clobber errno, to prove restore on rejected UID
   self.ret(self.uid)
  elif name=='__errno':self.ret(ERR)
  elif name=='readdir':
   i=self.positions[a];ent=self.entries[a]
   if i>=len(ent):self.ret(0)
   else:
    self.positions[a]=i+1
    # Android arm64 dirent:d_name starts at 0x13
    self.put(DIRENT,bytes(280));self.put(DIRENT+19,ent[i].encode()+b'\0')
    self.ret(DIRENT)
  elif name=='closedir':
   assert a in self.positions;del self.positions[a];self.trace.append(('closedir',a));self.ret(0)
  elif name=='stat':
   path=self.cstr(a).decode()
   self.trace.append(('stat',path))
   devs={'/dev/dri/card1':(1,stat.S_IFCHR),'/dev/dri/renderD128':(128,stat.S_IFCHR),'/dev/dri/renderD129':(129,stat.S_IFREG),'/dev/dri/renderD130':(2,stat.S_IFCHR)}
   if path in devs:
    n,mode=devs[path]
    if self.deny_node and path.startswith('/dev/dri/'):self.fail(errno.EACCES);return
    major=5 if path.endswith('130') else 226
    self.statbuf(b,mode|0o660,(major<<8)|n);self.ret(0)
   elif path in ('/sys/dev/char/226:1/device/drm','/sys/dev/char/226:128/device/drm','/sys/dev/char/226:129/device/drm'):
    self.statbuf(b,stat.S_IFDIR|0o755);self.ret(0)
   else:self.fail(errno.ENOENT)
  elif name=='fstat':
   if a!=100:self.fail(errno.EBADF)
   else:self.statbuf(b,stat.S_IFCHR|0o660,(226<<8)|128);self.ret(0)
  elif name=='readlink':
   path=self.cstr(a)
   if path in (b'/sys/dev/char/226:1/device/subsystem',b'/sys/dev/char/226:128/device/subsystem'):
    t=b'../../bus/platform';assert len(t)<c;self.put(b,t);self.ret(len(t))
   else:self.fail(errno.ENOENT)
  elif name in ('memset',):
   assert c<=0x100000;self.put(a,bytes([b&255])*c);self.ret(a)
  elif name in ('__memcpy_chk','memcpy','memmove'):
   self.put(a,self.get(b,c));self.ret(a)
  elif name in ('strncmp','strcmp'):
   x,y=self.cstr(a),self.cstr(b);self.ret(ncmp(x[:c],y[:c]) if name=='strncmp' else ncmp(x,y))
  elif name=='memcmp':self.ret(ncmp(self.get(a,c),self.get(b,c)))
  elif name in ('strncpy','__strncpy_chk2'):
   t=self.cstr(b)[:c];self.put(a,t+bytes(c-len(t)));self.ret(a)
  elif name=='__strncat_chk':
   t=self.cstr(a)+self.cstr(b)[:c];assert len(t)<d;self.put(a,t+b'\0');self.ret(a)
  elif name in ('__strrchr_chk','strrchr'):
   at=self.cstr(a).rfind(bytes([b&255]));self.ret(a+at if at>=0 else 0)
  elif name=='calloc':
   self.ret(self.alloc(a*b))
  elif name=='malloc':self.ret(self.alloc(a))
  elif name=='free':
   if a:
    assert a in self.allocs,('bad free',hex(a));self.allocs.remove(a)
   self.ret(0)
  elif name=='strdup':self.ret(self.dup(self.cstr(a)))
  elif name=='strndup':self.ret(self.dup(self.cstr(a)[:b]))
  elif name=='sscanf':
   assert self.cstr(b)==b'%u';self.put32(c,int(self.cstr(a)));self.ret(1)
  else:raise AssertionError(('unexpected libc call',name,hex(addr),self.trace[-4:]))
 def call(self,addr,args=(),helper=False,marker=0):
  sentinel={i:0x456700000000+i for i in range(19,30)}
  for i,v in sentinel.items():self.setreg(i,v)
  self.setreg(28,marker if helper else sentinel[28]);self.setreg(30,STOP)
  for i,v in enumerate(args):self.setreg(i,v)
  self.m.reg_write(UC_ARM64_REG_SP,STACK+0x1f000)
  self.m.emu_start(self.base+addr,STOP,timeout=3000000,count=999999)
  assert self.m.reg_read(UC_ARM64_REG_PC)==STOP,('did not return',hex(addr),self.trace[-6:])
  for i,v in sentinel.items():
   if helper and i==28:continue
   assert self.reg(i)==v,('callee-save',i,hex(self.reg(i)),hex(v))
  assert self.m.reg_read(UC_ARM64_REG_SP)==STACK+0x1f000
  return self.reg(0)
 def desc(self,p):
  nodes=self.get64(p);mask=self.get32(p+8);bt=self.get32(p+12);info=self.get64(p+16);devinfo=self.get64(p+24)
  names={i:self.cstr(self.get64(nodes+8*i)).decode() for i in range(3)if mask&(1<<i)}
  assert bt==2
  assert self.cstr(info)==b'/synthetic/display'
  if devinfo:assert self.cstr(self.get64(self.get64(devinfo)))==b'fixture,display'
  return mask,names
 def getdevices(self,*,listing=True):
  r=s32(self.call(OLD_GETDEVS,[0,OUT if listing else 0,4 if listing else 0]))
  if r<=0:return r,None
  if not listing:return r,None
  p=self.get64(OUT);assert p
  val=self.desc(p)
  self.call(self.defs['drmFreeDevice'],[OUT])
  assert self.get64(OUT)==0 and not self.allocs
  return r,val
 def byfd(self):
  r=s32(self.call(OLD_GETDEV2,[100,0,OUT]))
  if r:return r,None
  p=self.get64(OUT);assert p
  val=self.desc(p);self.call(self.defs['drmFreeDevice'],[OUT]);assert self.get64(OUT)==0 and not self.allocs
  return r,val

base=P(sys.argv[1]).read_bytes();patch=P(sys.argv[2]).read_bytes()
expected=(5,{0:'/dev/dri/card1',2:'/dev/dri/renderD128'})
for aslr in (0x100000,0x140000000):
 def fixture(new,**kwargs):return Fixture(patch if new else base,aslr,compiled=new,**kwargs)
 # Normal direct path, including pre-existing name filtering behavior.
 for new in (False,True):
  x=fixture(new); assert x.getdevices()==(1,expected);assert x.byfd()==(0,expected);assert x.getdevices(listing=False)==(1,None);assert not x.allocs
  assert not x.positions and not x.allocs
  assert all(it[1]!='/sys/class/drm' for it in x.trace if it[0]=='opendir')
  assert 'geteuid' not in x.calls
  traces=x.trace;probes=x.probes
  if not new:orig=(traces,probes)
  else:assert orig==(traces,probes),('normal path changed',aslr)
 for uid in (0,1000,1003):
  orig=fixture(False,uid=uid); new=fixture(True,uid=uid)
  assert orig.getdevices()==new.getdevices()==(1,expected)
  assert orig.byfd()==new.byfd()==(0,expected)
  assert orig.trace==new.trace and orig.probes==new.probes and 'geteuid' not in new.calls
 print(hex(aslr),'PASS normal GCam/root/HWC paths original machine-code APIs; same syscall trace and probes')
 # Reproduce original permission-denied failure, then execute exact patch.
 for err in (errno.EACCES,errno.EPERM):
  x=fixture(False,primary=err);assert x.getdevices()==(-err,None);assert x.byfd()==(-err,None)
  x=fixture(True,primary=err);assert x.getdevices()==(1,expected);assert x.byfd()==(0,expected);assert x.getdevices(listing=False)==(1,None)
  assert not x.positions and not x.allocs
  assert set(x.probes)=={'card1','renderD128','renderD129','renderD130','renderD131','card2'}
  assert ('stat','/sys/dev/char/5:2/device/drm') in x.trace
 print(hex(aslr),'PASS EACCES and EPERM only fallback; actual process_device+merge+getfd; reject connector, traversal, regular/non-DRM/missing nodes')
 for err in (errno.ENOENT,errno.EMFILE,errno.EINTR,errno.EIO,errno.ENOMEM,errno.ENOTDIR):
  x=fixture(True,primary=err);assert x.getdevices()==(-err,None); assert x.byfd()==(-err,None);assert 'geteuid' not in x.calls;assert ('opendir','/sys/class/drm') not in x.trace
 print(hex(aslr),'PASS unrelated directory errors unchanged')
 for uid in (0,1000,1002,2000,9999,20000,29000,98999,99000,99999,100000,105000,109999,120000,199999,0xffffffff):
  x=fixture(True,uid=uid,primary=errno.EACCES);assert x.getdevices()==(-errno.EACCES,None);assert x.byfd()==(-errno.EACCES,None);assert ('opendir','/sys/class/drm') not in x.trace and x.get32(ERR)==errno.EACCES
 for uid in (10000,10187,19999,110000,110187,119999,210000,319999):
  x=fixture(True,uid=uid,primary=errno.EACCES);assert x.getdevices()==(1,expected);assert x.byfd()==(0,expected)
 print(hex(aslr),'PASS app-only UID scope incl multiuser; root/system/HAL/SDK sandbox/isolated refused and original errno restored')
 for err in (errno.EACCES,errno.ENOENT,errno.EMFILE):
  x=fixture(True,primary=errno.EACCES,secondary=err);assert x.getdevices()==(-err,None);assert x.byfd()==(-err,None);assert not x.positions
 x=fixture(True,primary=errno.EACCES,deny_node=True);assert x.getdevices()==(0,None);assert x.byfd()==(-errno.ENODEV,None)
 x=fixture(True,primary=errno.EACCES,missing_bus=True);assert x.getdevices()==(0,None);assert x.byfd()==(-errno.ENODEV,None)
 print(hex(aslr),'PASS class failure errno, actual device denial and missing bus metadata fail closed')
 # Invalid arguments must fail without even attempting new enumeration.
 x=fixture(True,primary=errno.EACCES)
 assert s32(x.call(OLD_GETDEVS,[2,0,0]))==-errno.EINVAL
 assert s32(x.call(OLD_GETDEV2,[0xffffffff,0,0]))==-errno.EINVAL
 assert s32(x.call(OLD_GETDEV2,[99,0,OUT]))==-errno.EBADF
 assert not any(k=='opendir' for k,_ in x.trace)
 print(hex(aslr),'PASS unmodified public API invalid arguments')
print('All AArch64 actual-code fixtures PASS')
