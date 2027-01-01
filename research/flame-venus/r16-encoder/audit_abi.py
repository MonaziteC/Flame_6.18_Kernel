#!/usr/bin/env python3
import subprocess,hashlib,re,struct,json,pathlib,argparse
ap=argparse.ArgumentParser();ap.add_argument('--kernel-out',type=pathlib.Path,required=True);ap.add_argument('--module-dir',type=pathlib.Path,required=True);a=ap.parse_args()
base=a.kernel_out.resolve();modules=a.module_dir.resolve()
def readelf(*args):return subprocess.check_output(['readelf','--wide',*map(str,args)],text=True,encoding='latin-1')
exports={}
for d in [base,modules]:
 for line in (d/'Module.symvers').read_text().splitlines():
  crc,name,provider,kind,*rest=line.split();v=int(crc,16)
  # In the isolated three-module replacement, exports from the new core
  # supersede the old module copy. All kernel-provided CRCs remain pinned.
  if d==base or 'venus-core' not in provider:
   if name in exports:assert exports[name]==v,(name,exports[name],v)
  exports[name]=v
rows={}
for f in sorted((modules).glob('*.ko')):
 head=readelf('-h',f);assert 'AArch64' in head and 'REL (Relocatable file)' in head
 sym=readelf('-s',f);und={m[1] for m in re.finditer(r'^\s*\d+:\s+[0-9a-f]+\s+\d+\s+(?:\S+\s+)GLOBAL\s+\S+\s+UND\s+([^\s]+)\s*$',sym,re.M)}
 meta=dict(re.findall(r'^\s*\[\s*[0-9a-f]+\]\s+(\w+)=(.*)$',readelf('-p','.modinfo',f),re.M))
 assert meta['vermagic'].startswith('6.18.39-4k-g3dd93d5f1d92-dirty-f25-r15-joint ')
 sect=readelf('-S',f);assert '.BTF ' in sect and '.BTF.base ' in sect
 b=b''.join(bytes.fromhex(''.join(x.groups()[1:])) for x in re.finditer(r'^\s*0x([0-9a-f]+)\s+([0-9a-f]{8}) ([0-9a-f]{8}) ([0-9a-f]{8}) ([0-9a-f]{8})\s',readelf('-x','__versions',f),re.M))
 assert len(b)%64==0 and len(b)>=64
 crc={s.split(b'\0',1)[0].decode():c for c,s in struct.iter_unpack('<Q56s',b)}
 assert len(crc)==len(b)//64 and und<=crc.keys()
 assert all(exports.get(k)==v for k,v in crc.items()),[(k,v,exports.get(k)) for k,v in crc.items() if exports.get(k)!=v]
 rows[f.name]={'sha256':hashlib.sha256(f.read_bytes()).hexdigest(),'size':f.stat().st_size,'vermagic':meta['vermagic'],'crc_matches':len(crc),'strong_imports':len(und),'btf':True}
assert len(rows)==3
print(json.dumps({'modules':rows,'kernel_abi_source_sha256':hashlib.sha256((base/'vmlinux.symvers').read_bytes()).hexdigest(),'runtime_tested':False},indent=2))
