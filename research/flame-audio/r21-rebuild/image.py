from pathlib import Path as P
import hashlib,subprocess as sp,shutil,re
src=next(P('.').glob('vendor*img'))
out=P('candidate.img')
sha=lambda b:hashlib.sha256(b).hexdigest()
assert sha(src.read_bytes())=='ce0eb118e47965b20998109c671826acc980233d9cf424fc91b12a8aea00da88'
shutil.copyfile(src,out)
def dbg(path,cmd,wr=False):
 return sp.check_output(['debugfs']+(['-w'] if wr else [])+['-R',cmd,str(path)],text=True).strip()
for key,ino in [('audio.primary.msmnile.so',1326),('libflamecirrusspkrprot.so',3266),('audio_platform_info_flame_native.xml',3267),('mixer_paths_flame_native.xml',3268),('vendor_sepolicy.cil',828)]:
 orig=P('f17',key).read_bytes()
 data=P('payload',key).read_bytes()
 info=dbg(src,f'stat <{ino}>')
 assert 'Links: 1 ' in info and 'security.selinux' in info
 def blocks(img):
  line=dbg(img,f'stat <{ino}>').split('EXTENTS:')[-1]
  xs=[]
  for m in re.finditer(r'\((\d+)(?:-(\d+))?\):(\d+)(?:-(\d+))?',line):
   start,end,b,e=m.groups();assert int(start)==len(xs)
   xs.extend(range(int(b),int(e or b)+1))
  return xs
 ids=blocks(src)
 with src.open('rb') as f:
  def read(i):f.seek(i*4096);return f.read(4096)
  assert b''.join(map(read,ids))[:len(orig)]==orig
 if len(data)>4096*len(ids):
  assert ino==828 and len(data)<4096*(len(ids)+1)
  print(dbg(out,f'bmap -a <{ino}> {len(ids)}',True))
  ids=blocks(out)
 if key.endswith('.so'):
  assert len(data)<len(orig)
  data=data.ljust(len(orig),b'\0')
  P('payload',key).write_bytes(data)
 assert len(ids)==(len(data)+4095)//4096
 dbg(out,f'set_inode_field <{ino}> size {len(data)}',True)
 with out.open('r+b') as f:
  for j,block in enumerate(ids):
   f.seek(4096*block);f.write(data[j*4096:(j+1)*4096].ljust(4096,b'\0'))
 dbg(out,f'dump <{ino}> back')
 assert P('back').read_bytes()==data
 assert 'security.selinux' in dbg(out,f'stat <{ino}>')
 print(key,len(data),sha(data))
sp.run(['e2fsck','-fn',out],check=True)
print(sha(out.read_bytes()))
