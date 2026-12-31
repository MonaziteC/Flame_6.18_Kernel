"""Exact-image AArch64 DRM patch; refuse any other image or machine code."""
from pathlib import Path
import argparse, hashlib, json, struct, subprocess, sys
P=Path
p=argparse.ArgumentParser()
p.add_argument('base',type=P);p.add_argument('stub',type=P)
p.add_argument('stub_elf',type=P);p.add_argument('output',type=P)
a=p.parse_args()
OLD='ec7c62f2d631e20e31075468a1a80e2206feba2fe281b14ccf2195dd6c8a6290'
sha=lambda b:hashlib.sha256(b).hexdigest()
raw=a.base.read_bytes();stub=a.stub.read_bytes()
assert sha(raw)==OLD and len(raw)==133736
assert len(stub)%4==0 and 0<len(stub)<=0x310
assert raw[0x19cf0:0x1a000]==bytes(0x310)
s=subprocess.check_output(['readelf','-Ws',str(a.stub_elf)],text=True)
sy={}
for line in s.splitlines():
 t=line.split()
 if len(t)==8 and t[-1] in ('flame_open','flame_device','flame_end'):
  sy[t[-1]]=int(t[1],16)
assert sy.keys()=={'flame_open','flame_device','flame_end'}
assert sy['flame_open']==0x19cf0 and sy['flame_end']==0x19cf0+len(stub)
assert sy['flame_open']<sy['flame_device']<sy['flame_end']
assert 'There are no relocations' in subprocess.check_output(['readelf','-rW',str(a.stub_elf)],text=True)
base=bytearray(raw)
def u32(p):return struct.unpack_from('<I',base,p)[0]
def bl(pc,target):
 assert pc%4==target%4==0 and -(1<<27)<=target-pc<(1<<27)
 return 0x94000000|(((target-pc)//4)&0x3ffffff)
patches={0x11290:(0x199e0,sy['flame_open']),0x11bfc:(0x199e0,sy['flame_open']),
         0x112c8:(0x11530,sy['flame_device']),0x11c38:(0x11530,sy['flame_device'])}
for pc,(old,new) in patches.items():
 assert u32(pc)==bl(pc,old),(hex(pc),hex(u32(pc)))
 struct.pack_into('<I',base,pc,bl(pc,new))
header=(1,5,0xc000,0xc000,0xc000,0xdcf0,0xdcf0,0x4000)
assert struct.unpack_from('<II6Q',base,0xb0)==header
assert struct.unpack_from('<II6Q',base,0xe8)[:5]==(1,6,0x1c000,0x1c000,0x1c000)
struct.pack_into('<QQ',base,0xd0,0xdcf0+len(stub),0xdcf0+len(stub))
base[0x19cf0:0x19cf0+len(stub)]=stub
# Build ID note remains type/size/offset; give patched bytes a distinct ID.
old_id=bytes.fromhex('d3f2bc2e0d72e664dd21f9ee2792e928')
assert base[0x2a0:0x2b0]==struct.pack('<III4s',4,16,3,b'GNU\0')
assert base[0x2b0:0x2c0]==old_id
base[0x2b0:0x2c0]=bytes(16)
new_id=hashlib.sha256(base).digest()[:16]
base[0x2b0:0x2c0]=new_id
allowed=set(range(0xd0,0xe0))|set(range(0x2b0,0x2c0))|set(range(0x19cf0,0x19cf0+len(stub)))
for pc in patches:allowed.update(range(pc,pc+4))
changed={i for i,(x,y) in enumerate(zip(raw,base))if x!=y}
assert len(base)==len(raw) and changed<=allowed
a.output.write_bytes(base)
print(json.dumps({'old_sha256':sha(raw),'new_sha256':sha(base),'old_build_id':old_id.hex(),'new_build_id':new_id.hex(),'size':len(base),'changed_bytes':len(changed),'stub_bytes':len(stub),'symbols':{k:hex(v)for k,v in sy.items()},'call_sites':{hex(k):[hex(x)for x in v]for k,v in patches.items()},'allowed_ranges':['0xd0..0xdf','0x2b0..0x2bf',f'0x19cf0..0x{0x19cf0+len(stub)-1:x}',*[f'0x{k:x}..0x{k+3:x}'for k in patches]]},indent=2))
