from pathlib import Path as P
import hashlib,struct,subprocess
sha=lambda b:hashlib.sha256(b).hexdigest()
src=P('camera.msmnile.so').read_bytes()
assert sha(src)=='ca0ea5981e88e46b25426ce31c06874f3d33d2a91f5aac4aa6d5f1cccb04ab48'
subprocess.run(['clang','--target=aarch64-linux-android35','-c','metadata.S','-o','meta.o'],check=True)
subprocess.run(['llvm-objcopy','--only-section=.text','-O','binary','meta.o','meta.bin'],check=True)
code=P('meta.bin').read_bytes()
assert len(code)==12
out=bytearray(src)
for addr,old,new in [(0x49060,[0x3dc00100,0x3d800280],code[:8]),(0x51430,[0x4b000109],code[8:])]:
 off=addr-0x4000
 assert src[off:off+len(new)]==struct.pack('<'+'I'*len(old),*old)
 out[off:off+len(new)]=new
P('hal4.so').write_bytes(out)
# Execute exact resulting AArch64 blocks with the measured R3 inputs.
P('check.S').write_text('''
.text
.global _start
_start:
 adr x8,region
 sub sp,sp,#32
 mov x20,sp
 .incbin "hal4.so",0x45060,8
 ldp x3,x4,[x20]
 cbnz x3,bad
 adr x5,region
 ldr x6,[x5,#8]
 cmp x4,x6
 b.ne bad
 mov w0,90
 .incbin "hal4.so",0x4d428,40
 cmp w8,90
 b.ne bad
 mov x0,0
 b done
 bad: mov x0,1
 done: mov x8,93
 svc #0
 .balign 8
 region: .word 8,24,4032,3024
''')
subprocess.run(['clang','--target=aarch64-linux-gnu','-nostdlib','-static','-fuse-ld=lld','check.S','-o','geometry'],check=True)
subprocess.run(['qemu-aarch64','./geometry'],check=True)
print('ARM64: 0,0,4032,3024 and 90 degrees PASS',sha(out))
