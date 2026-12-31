from pathlib import Path as P
import hashlib,shutil,subprocess,struct
src=next(P('.').glob('*R4.img'))
def sha(b):return hashlib.sha256(b).hexdigest()
def cmd(x,image=src):return subprocess.check_output(['debugfs','-R',x,str(image)],stderr=subprocess.DEVNULL)
assert sha(src.read_bytes())=='524898fafab26a5fbcf1548fff0668b2542bbd44cc7f420cfd5741af43ee6020'
out=P(str(src).replace('R4','R5'))
shutil.copyfile(src,out)
def word(b,off,old,new):
 assert struct.unpack_from('<I',b,off)[0]==old
 return b[:off]+struct.pack('<I',new)+b[off+4:]
def change(name,fn,pad=b'\n'):
 b=cmd('cat '+name)
 blocks=list(map(int,cmd('blocks '+name).split()))
 assert blocks==list(range(blocks[0],blocks[0]+len(blocks))) and len(blocks)==(len(b)+4095)//4096
 new=fn(b)
 assert 0<len(new)<=len(b) and b!=new
 new=new.ljust(len(b),pad)
 with out.open('r+b') as f:
  o=blocks[0]*4096;f.seek(o);assert f.read(len(b))==b
  f.seek(o);f.write(new)
 assert cmd('cat '+name,out)==new
 print(name,sha(new))
def props(b):
 return b.rstrip()+b'''
vendor.flame.sensor.rpc_stage u:object_r:vendor_flame_listener_reg_prop:s0 exact string
vendor.flame.sensor.rpc_failed u:object_r:vendor_flame_listener_reg_prop:s0 exact bool
vendor.flame.sensor.release_reason u:object_r:vendor_flame_first_hal_prop:s0 exact enum waiter deadline rpc_exit
''' if len(b.rstrip())+300<=len(b) else props(b''.join(x for x in b.splitlines(keepends=True) if not x.startswith(b'#line ')).ljust(len(b),b'\n'))
change('/etc/selinux/vendor_property_contexts',props)
change('/etc/init/vendor.sensors.sscrpcd.rc',lambda b:b.split(b'# Only the real')[0]+P('src/rc.tail').read_bytes())
change('/bin/flame_sscrpcd',lambda b:P('listener').read_bytes(),b'\0')
# Use the per-boot release latch for both pre_boot_seed checks, independently of launcher timing.
def gate(b):
 assert b[0x108a:].startswith(b'vendor.flame.sensor.first_hal_released\0') and b[0x101f:].startswith(b'sys.boot_completed\0')
 return word(b,0x6188-0x4000,0x91007c00,0x91022800)
change('/bin/flame_ssc_gate',gate)
# /mnt only anchors openat2. O_PATH instead of requesting directory read permission. Keep nofollow, directory, cloexec, tmpfs and all resolve constraints.
change('/lib64/libflame_chre_sdsp.so',lambda b:word(b,0x6ac50-0x4000,0x72a00101,0x72a00501))
# The four AE FPS elements are one duplicated pair (dup v0.4s,w8). Publish one pair, no fabricated 30 fps.
def cam(b):
 assert sha(b)=='33adb3ee7792d3422dc0b48424550e8908510420f9b68df613951f02840e9dd3'
 assert struct.unpack_from('<I',b,0x46130)[0]==0x4e040d00
 return word(b,0x46144,0x52800083,0x52800043)
change('/lib64/hw/camera.msmnile.so',cam)
print('vendor',hashlib.file_digest(out.open('rb'),'sha256').hexdigest())
