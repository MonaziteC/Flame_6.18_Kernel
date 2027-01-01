#!/usr/bin/env python3
import argparse, pathlib, subprocess, re, struct, json, hashlib
ap=argparse.ArgumentParser();ap.add_argument('kbuild',type=pathlib.Path);ap.add_argument('baseline',type=pathlib.Path);ap.add_argument('new',type=pathlib.Path);a=ap.parse_args()
def run(*x):return subprocess.check_output(['readelf','--wide',*map(str,x)],text=True,encoding='latin-1')
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def module(p):
 assert 'AArch64' in run('-h',p)
 sections=run('-S',p);assert '.BTF.base ' in sections and '.BTF ' in sections
 m=dict(re.findall(r'^\s*\[\s*[0-9a-f]+\]\s+(\w+)=(.*)$',run('-p','.modinfo',p),re.M))
 s=run('-s',p);undef=set(re.findall(r'^\s*\d+:\s+[0-9a-f]+\s+\d+\s+\S+\s+GLOBAL\s+\S+\s+UND\s+(\S+)\s*$',s,re.M))
 b=b''.join(bytes.fromhex(''.join(m)) for m in re.findall(r'^\s*0x[0-9a-f]+\s+([0-9a-f]{8}) ([0-9a-f]{8}) ([0-9a-f]{8}) ([0-9a-f]{8})\s',run('-x','__versions',p),re.M))
 vers={s.split(b'\0',1)[0].decode():c for c,s in struct.iter_unpack('<Q56s',b)}
 assert len(vers)==len(b)//64 and undef<=set(vers) and 'module_layout' in vers
 return m,vers,undef
base,av,ai=module(a.baseline);new,bv,bi=module(a.new)
assert base==new and new['name']=='ftm5' and new['vermagic'].split()[0]==(a.kbuild/'include/config/kernel.release').read_text().strip()
ex={x.split()[1]:int(x.split()[0],16) for x in (a.kbuild/'Module.symvers').read_text().splitlines()}
assert all(ex[k]==v for k,v in bv.items())
print(json.dumps({'metadata':new,'module_sha256':sha(a.new),'r13_module_sha256':sha(a.baseline),'r13_Module.symvers_sha256':sha(a.kbuild/'Module.symvers'),'r13_config_sha256':sha(a.kbuild/'.config'),'all_import_crcs_match':True,'ver_crc_count':len(bv),'undefined_strong':len(bi),'new_undefined_imports':sorted(bi-ai),'no_longer_used':sorted(ai-bi)},indent=2))
