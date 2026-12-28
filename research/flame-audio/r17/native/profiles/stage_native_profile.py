#!/usr/bin/env python3
"""Offline only. Input is an explicit separate extracted vendor copy, never a device or the vendor image.
Preserve the entire matching stock normal-init DB set; no original calibration content is included.
Use --install on a scratch image-staging directory; --check for a validation-only pass after packaging."""
import argparse,hashlib,json,os,stat
from pathlib import Path
HERE=Path(__file__).resolve().parent
CARD='Google-Pixel-4'
SRC='sm8150-iaxxx-flame-snd-card'
FILES=json.loads((HERE/'board-hashes.json').read_text())
XML=('audio_platform_info_flame_native.xml','mixer_paths_flame_native.xml')
def reg(p):
 st=p.lstat()
 if not stat.S_ISREG(st.st_mode):raise ValueError(f'not regular: {p.name}')
 return st
def tree(p,root):
 if p.resolve()!=p or not p.is_dir() or root not in (p,*p.parents):raise ValueError(f'not a plain staging directory: {p}')
def names(p):return {e.name for e in p.iterdir() if '.acdb' in e.name or '.qwsp' in e.name}
def actual(p):
 reg(p)
 return (p.stat().st_size,hashlib.sha256(p.read_bytes()).hexdigest())
def do(root,install=False):
 root=Path(root).absolute()
 if root in (Path('/'),Path('/vendor'),Path('/system/vendor')):raise ValueError('offline copy required')
 etc=root/'etc';db=etc/'acdbdata';o=db/'OEM';s=o/SRC;n=o/CARD
 for p in (root,etc,db,o,s):tree(p,root)
 common='adsp_avs_config.acdb'; board=set(FILES)-{common}
 if names(db)!={common} or names(s)!=board:raise ValueError('unexpected stock initialization set')
 for f,h in FILES.items():
  if actual((db if f==common else s)/f)!=tuple(h):raise ValueError(f'wrong source identity: {f}')
 if install:
  if n.exists() or n.is_symlink() or any((etc/k).exists() or (etc/k).is_symlink() for k in XML):
   raise ValueError('new files only; staging target already occupied')
  n.mkdir(mode=0o755)
  for f in sorted(board):os.link(s/f,n/f,follow_symlinks=False)
  for k in XML:
   with (etc/k).open('xb') as w:w.write((HERE/k).read_bytes())
 tree(n,root)
 if names(n)!=board:raise ValueError('missing or additional loader input')
 for f in board:
  x,y=reg(n/f),reg(s/f)
  if (x.st_dev,x.st_ino)!=(y.st_dev,y.st_ino):raise ValueError(f'not same source inode: {f}')
 for k in XML:
  if actual(etc/k)!=actual(HERE/k):raise ValueError(f'wrong XML: {k}')
if __name__=='__main__':
 a=argparse.ArgumentParser(description=__doc__)
 a.add_argument('vendor_tree');g=a.add_mutually_exclusive_group(required=True);g.add_argument('--install',action='store_true');g.add_argument('--check',action='store_true')
 x=a.parse_args();do(x.vendor_tree,x.install);print('PASS original full Flame board dataset + common AVS, dedicated native XML; runtime /vendor must remain read-only')
