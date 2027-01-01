from pathlib import Path
import hashlib,json,subprocess,struct
import re,sys
if len(sys.argv)!=5: raise SystemExit('usage: audit-signed-pair.py SIGNED_DIR R15_ELF RETAINED_LIB_DIR ORIGINAL_PUBLIC_DER')
d,r15,deps,oldder=map(lambda x:Path(x).resolve(),sys.argv[1:])
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
def reout(*a):return subprocess.check_output(['readelf','--wide',*map(str,a)],text=True)
def syms(path):
 out={}
 for line in reout('--dyn-syms',path).splitlines():
  q=line.split()
  if len(q)<8 or not q[0].endswith(':') or not q[0][:-1].isdigit():continue
  item=(q[6]=='UND',q[3],q[4],q[5],int(q[2]))
  name=q[7]
  if name in out: assert out[name]==item,name
  out[name]=item
 return out
def dynamic(path):
 t=reout('-d',path)
 return (re.findall(r'\(NEEDED\).*?\[([^\]]*)\]',t),re.findall(r'\(SONAME\).*?\[([^\]]*)\]',t))
def module_version(path):
 row=next(x.split() for x in reout('--dyn-syms',path).splitlines() if x.rstrip().endswith(' ipaModuleInfo'))
 addr,size,n=int(row[1],16),int(row[2]),int(row[6])
 m=re.search(r'^\s*\[\s*'+str(n)+r'\]\s+\S+\s+\S+\s+([0-9a-f]+)\s+([0-9a-f]+)\s+',reout('-SW',path),re.M)
 assert m
 sectionAddr,offset=map(lambda x:int(x,16),m.groups());where=addr-sectionAddr+offset;data=path.read_bytes()[where:where+size]
 api,v=struct.unpack('<II',data[:8])
 return {'api':api,'pipeline_version':v,'size':len(data),'name':data[8:].split(b'\x00')[0].decode()}
def export_sig(t):return (t[1],t[2],t[3],t[4] if t[1] in ('OBJECT','TLS') else 0)
base=syms(r15);oldexports={k:v for k,v in base.items() if not v[0]}
hal=syms(deps/'camera.msmnile.so');halimports={k:v for k,v in hal.items() if v[0]};shared={k for k in halimports if k in oldexports}
assert shared
results={}
for nm in ('libcamera.so','libcamera-default.so'):
 p=d/nm; s=syms(p); exp={k:v for k,v in s.items() if not v[0]}
 bad={k:(oldexports[k],exp.get(k)) for k in shared if k not in exp or export_sig(exp[k])!=export_sig(oldexports[k])}
 assert not bad,bad
 assert dynamic(p)==dynamic(r15)
 assert p.read_bytes().count((d/'development-public.der').read_bytes())==1
 assert oldder.read_bytes() not in p.read_bytes()
 for file in ('ipa_soft_simple.so','soft_ipa_proxy'):
  q=syms(d/file)
  needed_core={k for k,v in q.items() if v[0] and (k in exp or k in oldexports)}
  assert needed_core
  missing=needed_core-set(exp);assert not missing,(file,missing)
 results[nm]={'sha256':sha(p),'HAL_existing_imports_resolved':len(shared),'NEEDED':dynamic(p)[0],'SONAME':dynamic(p)[1],
              'IPA_core_imports':sum(v[0] and k in exp for k,v in syms(d/'ipa_soft_simple.so').items()),
              'worker_core_imports':sum(v[0] and k in exp for k,v in syms(d/'soft_ipa_proxy').items())}
old=module_version(deps/'ipa_soft_simple.so');new=module_version(d/'ipa_soft_simple.so')
assert old['pipeline_version']==0 and new['pipeline_version']==1 and old['api']==new['api']
assert 'libcamera.so' in dynamic(d/'ipa_soft_simple.so')[0] and 'libcamera.so' in dynamic(d/'soft_ipa_proxy')[0]
out={'reference_r15':sha(r15),'candidate_abi':results,'original_ipa_module':old,'new_ipa_module':new,
 'existing_HAL_required_exports_preserved':True,'core_ipa_proxy_pair_link_no_undefined':True,
 'new_development_signature_verified':True,'old_signatures_rejected':True,'phone_qualification':False}
(d/'abi.json').write_text(json.dumps(out,indent=2)+'\n')
print(json.dumps(out,indent=2))
