#!/usr/bin/env python3
"""Small deterministic boot-v2/CPIO fixture and negative gates, plus actual R6 read-only parse."""
import gzip,importlib.util,struct,sys
from pathlib import Path

def module(name,file):
 s=importlib.util.spec_from_file_location(name,file);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
root=Path(__file__).resolve().parent
p=module('pack',root/'repack-r7.py');v=module('check',root/'verify-r7.py')
def elf(release):
 st=b'\0.shstrtab\0.modinfo\0';mi=b'vermagic='+release.encode()+b' SMP preempt mod_unload modversions aarch64\0'
 h=bytearray(64);h[:6]=b'\x7fELF\x02\x01';h[6]=1
 struct.pack_into('<HHI',h,16,1,183,1)
 off1=len(h);off2=off1+len(st);shoff=(off2+len(mi)+7)&~7
 struct.pack_into('<Q',h,40,shoff);struct.pack_into('<HHHHHH',h,52,64,0,0,64,3,1)
 b=bytes(h)+st+mi+bytes(shoff-off2-len(mi))
 def sec(name,typ,off,n):return struct.pack('<IIQQQQIIQQ',name,typ,0,0,off,n,0,0,1,0)
 return b+bytes(64)+sec(1,3,off1,len(st))+sec(11,1,off2,len(mi))
def record(n,b,mode=0o100644):
 name=n.encode()+b'\0'
 vals=(11,mode,0,0,1,0,len(b),0,0,0,0,len(name),0)
 h=b'070701'+b''.join(f'{x:08x}'.encode() for x in vals)
 raw=h+name;raw+=bytes((-len(raw))%4);raw+=b;raw+=bytes((-len(raw))%4);return raw
def kimg(rel):
 b=bytearray(64);b[56:60]=b'ARMd'
 return bytes(b)+b'Linux version '+rel.encode()+b' test fixture\0'
def fails(fn):
 try:fn()
 except (AssertionError,ValueError,struct.error):return
 raise AssertionError('negative fixture unexpectedly accepted')
oldrel='6.18.39-f25-camssc-r2';newrel='6.18.39-f25-r7'
names=['.','dev','drivers','init','mount-android','proc','ramcfg.ext4','sys']+['drivers/'+x for x in sorted(p.NEEDED)]+['TRAILER!!!']
oldmod={x:elf(oldrel) for x in p.NEEDED};newmod={x:elf(newrel) for x in p.NEEDED}
oldrd=b''.join(record(n,oldmod[Path(n).name] if n.startswith('drivers/') else (n.encode() if n in ('init','mount-android','ramcfg.ext4') else b'')) for n in names)
oldrd+=bytes((-len(oldrd))%512)
header=bytearray(4096);header[:8]=b'ANDROID!'
for idx,num in ((12,0x10008000),(20,0x11000000),(36,4096),(40,2),(1644,1660)):struct.pack_into('<I',header,idx,num)
struct.pack_into('<Q',header,1652,0x11f00000)
cmd=b'androidboot.slot_suffix=_b androidboot.flame_sensor_registry=1';header[64:64+len(cmd)]=cmd
dtb=b'fixture DTB';original=p.compose(bytes(header),[gzip.compress(kimg(oldrel),mtime=0),gzip.compress(oldrd,mtime=0),b'',b'',dtb])
oh,op=p.unpack(original);ng=gzip.compress(kimg(newrel),mtime=0)
newrd=p.rebuild_ram(oldrd,newmod,newrel);candidate=p.compose(oh,[ng,gzip.compress(newrd,mtime=0),b'',b'',dtb])
result=v.verify_pair(original,candidate,ng,kimg(newrel),dtb,newmod,newrel)
assert result['matched_updated_modules']==8 and result['unchanged_nonmodule_cpio_records']==9
bad=bytearray(candidate);bad[576]^=1;fails(lambda:v.parse_image(bytes(bad)))
bad=bytearray(candidate);bad[4096+len(ng)]=1;fails(lambda:v.parse_image(bytes(bad)))
bad=bytearray(candidate);bad[64]^=1;fails(lambda:v.verify_pair(original,bytes(bad),ng,kimg(newrel),dtb,newmod,newrel))
wrong=dict(newmod);wrong['flamelog.ko']=elf(oldrel);fails(lambda:p.rebuild_ram(oldrd,wrong,newrel))
wrong=dict(newmod);wrong.pop('flamelog.ko');fails(lambda:p.rebuild_ram(oldrd,wrong,newrel))
bad=oldrd[:oldrd.find(b'TRAILER!!!')];fails(lambda:p.walk(bad))
print('fixture positive and 6 negative cases PASS',result['section_offsets'])
if len(sys.argv)>1:
 r=Path(sys.argv[1]);actual=r.read_bytes();assert p.sha(actual)==p.BASE_SHA
 h,parts=p.unpack(actual);assert h==v.parse_image(actual)[0] and parts==v.parse_image(actual)[1] and p.compose(h,parts)==actual
 x=p.walk(gzip.decompress(parts[1]));y,order=v.walk_cpio(gzip.decompress(parts[1]))
 assert len(x)==len(y)==17 and [r[0] for r in x]==order
 assert all(p.mod_vermagic(r[3]).split()==v.elf_vermagic(r[3]) for r in x if r[0].endswith('.ko'))
 print('actual R6 byte-exact recompose and independent parsing of all 17 entries/8 modinfo records PASS')

