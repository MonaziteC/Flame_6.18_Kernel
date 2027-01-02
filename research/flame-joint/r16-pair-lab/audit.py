import hashlib,json,zipfile,pathlib,struct,subprocess
if not __debug__:raise SystemExit("assertions required")
p=pathlib.Path('Flame-R16')
sha=lambda b:hashlib.sha256(b).hexdigest()
for line in (p/'SHA256SUMS').read_text().splitlines():
 h,f=line.split(None,1);assert sha((p/f).read_bytes())==h
with zipfile.ZipFile(next(pathlib.Path('.').glob('R16-Joint*zip'))) as z:
 j=json.loads((p/'evidence/peer-kmi-all.json').read_bytes())['actual_modules']
 assert z.read('evidence/peer-kmi-all.json')==(p/'evidence/peer-kmi-all.json').read_bytes()
 syms={x.split()[1]:int(x.split()[0],16) for x in z.read('kernel/Module.symvers').decode().splitlines()}
 n=0; allmods=set()
 for f in [f for f in z.namelist() if f.endswith('.ko')]:
  b=z.read(f);name=f.split('/')[-1];assert sha(b)==j[name]['sha256'];allmods.add(name)
  if (p/'modules'/name).exists():assert b==(p/'modules'/name).read_bytes()
  off=struct.unpack_from('<Q',b,40)[0];sz,count,idx=struct.unpack_from('<HHH',b,58)
  def section(i):
   x,y=struct.unpack_from('<QQ',b,off+i*sz+24);return b[x:x+y]
  st=section(idx)
  for i in range(count):
   if st[struct.unpack_from('<I',b,off+i*sz)[0]:].split(b'\0')[0]!=b'__versions':continue
   for crc,s in struct.iter_unpack('<Q56s',section(i)):
    s=s.split(b'\0')[0].decode();assert syms.get(s)==crc,(name,s,crc);n+=1
 assert len(allmods)==109 and n==5957 and allmods==set(j)
 print(len(allmods),n)
