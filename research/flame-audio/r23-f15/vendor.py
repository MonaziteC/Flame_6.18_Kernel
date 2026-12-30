"""Run on a throwaway copy of the exact raw F7 vendor, after verifying the input hash."""
from pathlib import Path
import hashlib,sys
p=Path(sys.argv[1])
def digest():
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
if digest()!='2851d1cf1b3cb99afa60f2edc7721486b9d369a1f764f89ca8640196ca604d06':
 raise ValueError("wrong F7 input")
with p.open('r+b') as f:
 def replace(pos,n,fn):
  f.seek(pos);a=f.read(n);b=fn(a)
  assert len(a)==len(b)==n and a!=b
  f.seek(pos);f.write(b)
 def board(a):
  # Keep the existing backlight actions, drop the historical boot-completed block.
  pre,seq=a.split(b'on property:sys.boot_completed=1\n')
  assert seq.count(b'/state start')==4
  new=pre.split(b'# Flame 6.18 v29r5')[0]+b'on post-fs-data\n'+seq
  return new+b'#'+b' '*(len(a)-len(new)-2)+b'\n'
 def display(a):
  b=a
  for key,old,new in [('ro.vendor.hwc.drm.min_refresh_rate','85','55'),
   ('ro.surface_flinger.set_idle_timer_ms','80','1000'),
   ('ro.surface_flinger.set_touch_timer_ms','200','1500'),
   ('ro.surface_flinger.support_kernel_idle_timer','true','false'),
   ('ro.surface_flinger.use_content_detection_for_refresh_rate','false','true')]:
   x=(key+'='+old+'\n').encode();assert b.count(x)==1
   b=b.replace(x,(key+'='+new+'\n').encode())
  assert b.startswith(b'#####') and len(b)-len(a)==3
  return b[3:]
 def floor(a):
  # ELF64 .text PT_LOAD vaddr-offset=0x4000. ready+0x40 cmp x8,#120 -> cmp x8,#0.
  # Retain clock_gettime failure, signed negative rejection and all supplier reads.
  assert a.hex()=='e80740f91fe101f1ab030054'
  return bytes.fromhex('e80740f91f0100f1ab030054')
 replace(176378*4096,1478,board)
 replace(2373*4096,9307,display)
 replace(176585*4096+0xc84,12,floor)
print(digest())
