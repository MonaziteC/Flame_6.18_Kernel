from pathlib import Path as P
import gzip,hashlib,re,struct
h=hashlib.sha256
a=next(P('.').glob('vendor*img'));dest=P('candidate.img')
n=0
with a.open('rb') as x,dest.open('rb') as y,gzip.GzipFile('result/R21.delta.gz','wb',mtime=0) as z:
 while True:
  off=x.tell();u=x.read(1048576);v=y.read(1048576)
  if not u:break
  if u==v:continue
  xor=(int.from_bytes(u,'little')^int.from_bytes(v,'little')).to_bytes(len(u),'little')
  for m in re.finditer(b'[^\x00]+',xor):
   i,j=m.span();z.write(struct.pack('<II',off+i,j-i)+v[i:j]);n+=1
src=h(a.read_bytes()).hexdigest();dst=h(dest.read_bytes()).hexdigest();delta=h(P('result/R21.delta.gz').read_bytes()).hexdigest()
print(src,dst,delta,n)
assert src=='ce0eb118e47965b20998109c671826acc980233d9cf424fc91b12a8aea00da88'
assert dst=='3b5e56e51aa715ea3e12e3c9f70952537e763195c298cf47b7d31e369cd9e4dc'
P('delta.info').write_text('\n'.join([src,dst,delta,str(n)]))
