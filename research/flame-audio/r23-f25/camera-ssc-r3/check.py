import zipfile,hashlib
from pathlib import Path as P
with zipfile.ZipFile(next(P().glob('*R2.zip'))) as z, z.open(next(p for p in z.namelist() if p.startswith('vendor'))) as b,open('v.img','rb') as f:
 n=0;changes=[];h=hashlib.sha256()
 while a:=b.read(1024*1024):
  h.update(a);r=f.read(len(a))
  if a!=r:
   for i,(x,y) in enumerate(zip(a,r)):
    if x!=y:
     pos=n+i
     assert 176590*4096<=pos<176590*4096+20864 or 2379*4096<=pos<2379*4096+32496
     changes.append(pos)
  n+=len(a)
 assert n==941215744 and h.hexdigest()=='0f9ef9d1c00437f5b4021eb8c6e3e231661ee8ae8b69a78eae88787fe780619a'
 print(n,len(changes),'bytes changed only in 2 approved extents')
