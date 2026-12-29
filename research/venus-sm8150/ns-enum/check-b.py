"""Read the ARM64 B Image export table and verify actual module CRCs offline."""
from pathlib import Path
import struct,sys,re,subprocess,gzip,hashlib
img=Path(sys.argv[1]).read_bytes()
assert hashlib.sha256(img).hexdigest()=='0d0baf14481e7a494ba1c3c901c91b57c69125b5a6b47964302414d834547101'
b=gzip.decompress(img[4096:4096+struct.unpack_from('<I',img,8)[0]])
def name(p):
    q=p+struct.unpack_from('<i',b,p)[0]
    if 0<q<len(b):
        m=re.compile(rb'[a-zA-Z_][a-zA-Z_0-9.]{0,199}\0').match(b,q)
        if m:return m[0][:-1].decode()
    return ''
targets={m.start() for m in re.finditer(b'of_changeset_action\0',b)}
for i,(off,) in enumerate(struct.iter_unpack('<i',b)):
    pos=i*4
    if pos+off in targets and name(pos+12).startswith('of_changeset_'):break
else:raise ValueError('export anchor missing')
lo=hi=pos
while name(lo-12) and name(lo-12)<name(lo):lo-=12
while name(hi+12)>name(hi):hi+=12
symbols=[name(p) for p in range(lo,hi+1,12)]
n=len(symbols)
assert n>10000,n
crc=struct.unpack_from('<%dI'%n,b,hi+8)
exports=dict(zip(symbols,crc))
print('B exports',n,'changeset_action',hex(exports['of_changeset_action']))
if not __debug__ or len(sys.argv)<3: raise ValueError('Need reference modules and assertions')
for mod in sys.argv[2:]:
    data=subprocess.check_output(['modprobe','--show-modversions',mod],text=True)
    pairs=[line.split() for line in data.splitlines()]
    assert pairs
    bad=[fn for val,fn in pairs if exports.get(fn)!=int(val,16)]
    print(Path(mod).name,len(pairs),'imports. Unmatched in vmlinux:',bad)
    if bad: raise ValueError(mod)
# Print vmlinux exports only. Never edit the modules or their __versions.
import os
if os.getenv('B_EXPORTS'):
    rows=[]
    assert n == 18856
    for i,s in enumerate(symbols):
        flag=b[hi+8+4*n+i]
        assert flag<=3
        p=lo+12*i+4
        rel=struct.unpack_from('<i',b,p)[0]
        ns=b[p+rel:b.index(b'\0',p+rel)].decode() if rel else ''
        assert ns.isprintable()
        rows.append(f"0x{crc[i]:08x}\t{s}\tvmlinux\tEXPORT_SYMBOL{'_GPL' if flag&1 else ''}\t{ns}\n")
    Path(os.environ['B_EXPORTS']).open('x').writelines(rows)
