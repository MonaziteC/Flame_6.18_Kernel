#!/usr/bin/env python3
"""Read release ZIP without extracting/duplicating vendor.img. Refuse old/unpaired kit."""
import argparse,collections,hashlib,zipfile
from pathlib import Path, PurePosixPath, PureWindowsPath
def main(z):
 with zipfile.ZipFile(z) as f:
  entries=[a for a in f.infolist() if not a.is_dir()]
  mp={};names=set();last={}
  for a in entries:
   p=PurePosixPath(a.filename);w=PureWindowsPath(a.filename)
   assert not a.flag_bits & 1 and not p.is_absolute() and not w.drive and not w.root and '..' not in p.parts and '\\' not in a.filename and str(p)==a.filename,repr(a.filename)
   n=str(w).casefold(); assert n not in names,a.filename;names.add(n)
   assert (a.external_attr>>16)&0o170000!=0o120000,a.filename
   with f.open(a) as b: h=hashlib.file_digest(b,'sha256').hexdigest()
   mp[a.filename]=h; last.setdefault(p.name,[]).append((a.filename,h))
  required={'1-loader.img':'0d59ef26bbf70e63d68a53dd1d30cab0590c1a7315c6183d2a0a216bb731badc','2-ram.img':'a32e9c45d0b1cfe680ba93ba649e82e05c10edea4520cb7b3721588ebbfb0700','vendor_Flame_R23-F25-Camera-SSC-R2.img':'0f9ef9d1c00437f5b4021eb8c6e3e231661ee8ae8b69a78eae88787fe780619a'}
  for n,h in required.items():
   arr=last[n];assert len(arr)==1 and arr[0][1]==h,(n,arr)
   print('OK',arr[0][0],h)
  for k in last:
   assert not k.lower().endswith('.img') or k in required,'unknown raw image: '+k
  print(f'{len(entries)} payload records: all ZIP CRCs and three raw images verified; no extra .img')
  for k in last:
   if k.lower().endswith(('.bat','.cmd','.ps1')):print('WIN',k)
 p=Path(z)
 with p.open('rb') as f: print('ZIP256',hashlib.file_digest(f,'sha256').hexdigest(),p.stat().st_size)
if __name__=='__main__':
 import sys;main(sys.argv[1])
