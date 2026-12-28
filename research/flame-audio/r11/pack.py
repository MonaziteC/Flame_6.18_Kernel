"""Build an Android boot v2 image from checked R7 transport artifacts and the new Image."""
from pathlib import Path as P
import gzip,zlib,struct,hashlib,shutil,re
R=P('r7/kit')
T=P('r11/test')
T.mkdir(exist_ok=True,parents=True)
K=T/'kit'
shutil.copytree(R,K,dirs_exist_ok=True)
def bootid(*args):
 h=hashlib.sha1()
 for x in args:
  h.update(x)
  h.update(struct.pack('<I',len(x)))
 return h.digest().ljust(32,b'\0')
def pad(data):return data+bytes(-len(data)%4096)
def checksum(fn):return hashlib.sha256(P(fn).read_bytes()).hexdigest()
b=(R/'2-ram.img').read_bytes()
assert b[:8]==b'ANDROID!' and struct.unpack_from('<II',b,36)==(4096,2)
k=struct.unpack_from('<I',b,8)[0]
old=b[4096:4096+k]
assert struct.unpack_from('<I',b,24)==(0,) and struct.unpack_from('<IQ',b,1632)==(0,0)
dtb=P('r7/dtb').read_bytes()
rd=P('r7/ramdisk').read_bytes()
assert b[576:608]==bootid(old,rd,b'',b'',dtb)
assert b[4096:]==pad(old)+pad(rd)+pad(dtb)
dtb=P('r11/dtb').read_bytes()
assert hashlib.sha256(dtb).hexdigest() == '51ea6a2d44efe1303dd7efb37ee06f612aaf129103ebf5c820cf980374d169a2'
rd=P('r10/ramdisk').read_bytes()
assert rd==P('vm/ramdisk.gz').read_bytes()
img=P('repo/phone-out/arch/arm64/boot/Image').read_bytes()
assert img!=gzip.decompress(old) and b'Flame Media Result\0' in img and b'Flame Media Command\0' in img
conf=zlib.decompress(img[img.index(b'IKCFG_ST')+8:],31)
assert conf==P('repo/phone-out/.config').read_bytes()
assert b'CONFIG_SND_SOC_QDSP6_FLAME_RESEARCH=y\n' in conf
assert img==P('vm/kernel/artifacts/Image').read_bytes()
assert hashlib.sha256(img).hexdigest() in P('r11/logs/qemu.log').read_text()
print(re.search(b'Linux version [^\0]+',img).group().decode().strip())
ker=gzip.compress(img,compresslevel=6,mtime=0)
h=bytearray(b[:4096]);struct.pack_into('<I',h,8,len(ker))
struct.pack_into('<I',h,16,len(rd))
struct.pack_into('<I',h,1648,len(dtb))
h[576:608]=bootid(ker,rd,b'',b'',dtb)
new=bytes(h)+pad(ker)+pad(rd)+pad(dtb)
assert new[4096+len(pad(ker)):]==pad(rd)+pad(dtb)
(K/'2-ram.img').write_bytes(new)
(K/'SHA256SUMS').write_text(''.join(checksum(K/f)+'  '+f+'\n' for f in ['1-loader.img','2-ram.img']))
assert checksum(K/'1-loader.img')==checksum(R/'1-loader.img')
for f in [K/'1-loader.img',K/'2-ram.img',P('r11/dtb'),P('r10/ramdisk'),P('vm/kernel/artifacts/Image')]:
 print(f.stat().st_size,checksum(f),f)
ss=P('vm/stage1');ss.mkdir(exist_ok=True)
x=(R/'1-loader.img').read_bytes();x=x[4096:4096+struct.unpack_from('<I',x,8)[0]]
o=zlib.decompressobj(31);o.decompress(x);left=o.unused_data
assert o.eof and left.startswith(b'\xd0\x0d\xfe\xed')
(ss/'loader.gz').write_bytes(x[:-len(left)]);(ss/'loader.dtb').write_bytes(left)
P('vm/artifacts').mkdir(exist_ok=True)
P('vm/artifacts/probe.dtb').write_bytes(dtb)
p=K/'Probe.ps1'
s=p.read_text(encoding='utf-8-sig')
s=s.replace('V29 diagnostic USB only. No ADB. Recording up to 260 seconds.', 'V29 R11 RAM boot. Run 02-Test.cmd separately when Android is ready. CDC capture up to 260 s.')
p.write_bytes(s.replace('\n','\r\n').encode('utf-8-sig'))
(K/'README.md').write_text('''# Flame V29 R11 private audio RAM test

Read the instructions one folder above. Only for the non-XL Pixel 4 (flame)
already on the working 6.18 vendor and active slot b. Use 01-Boot.cmd
at the original unlocked fastboot prompt. Keep the window open. After
Android reaches the home screen, use 02-Test.cmd in a separate window.
This engineering build exercises muted DSP transactions only.

The two fastboot boot commands load RAM images. No partition flash or slot
switch. Normal Android boot can write userdata. Keep a current backup.
If boot does not reach the home screen, keep boot-v29-*.log and usb.log.
Use the previous known working RAM kit on the next boot if necessary.
''')
