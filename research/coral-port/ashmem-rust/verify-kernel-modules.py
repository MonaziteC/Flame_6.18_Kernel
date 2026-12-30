#!/usr/bin/env python3
"""Read-only AArch64 module ELF ABI audit for both basic and extended versions."""
from pathlib import Path
import hashlib,json,os,struct,sys
root=Path(os.environ.get('FLAME_WORK_ROOT', str(Path(__file__).resolve().parent))).resolve();out=root/'out';ext=root/'external-boot/ext'
def sections(path):
 p=path.read_bytes();assert p[:6]==b'\x7fELF\x02\x01' and struct.unpack_from('<H',p,18)[0]==183,(path,'not ARM64 ELF')
 shoff=struct.unpack_from('<Q',p,40)[0]; ents,num,idx=struct.unpack_from('<3H',p,58)
 assert ents>=64 and shoff+ents*num<=len(p) and idx<num,path
 def section(i):
  base=shoff+i*ents;no=struct.unpack_from('<I',p,base)[0];typ=struct.unpack_from('<I',p,base+4)[0];o,n=struct.unpack_from('<QQ',p,base+24)
  if typ==8:return no,b''
  assert o+n<=len(p),(path,i,o,n)
  return no,p[o:o+n]
 names=section(idx)[1]; result={names[no:].split(b'\0')[0]:val for no,val in map(section,range(num))}
 return result,hashlib.sha256(p).hexdigest()
sym={}
for f in (out/'Module.symvers',ext/'Module.symvers'):
 for l in f.read_text().splitlines():
  q=l.split()
  if len(q)<2:continue
  crc=int(q[0],16);name=q[1].encode()
  assert name not in sym or sym[name]==crc,(f,q)
  sym[name]=crc
expected='6.18.39-4k-g3dd93d5f1d92-dirty-ashmem-rust'
release=(out/'include/config/kernel.release').read_text().strip()
assert release==expected,release
baseline=Path(os.environ['FLAME_BASELINE_OUT'])
old_order=set((baseline/'modules.order').read_text().splitlines())
new_order=set((out/'modules.order').read_text().splitlines())
assert old_order<=new_order,(sorted(old_order-new_order),sorted(new_order-old_order))
boot_modules={'boot_watch.ko','flamelog.ko','ftm5.ko','i2c-qcom-geni.ko','max1720x_battery.ko','pm8941-pwrkey.ko','qcom_tsens.ko','rtc-pm8xxx.ko'}
actual_boot={p.name for p in ext.rglob('*.ko')};assert actual_boot==boot_modules,(actual_boot,boot_modules)
report=[]
for label,paths in [('in_tree',sorted(out.rglob('*.ko'))),('ram_boot',sorted(ext.rglob('*.ko')))]:
 print(label,len(paths))
 for p in paths:
  sect,sha=sections(p)
  modinfo=sect[b'.modinfo'].split(b'\0')
  modes=[x.decode() for x in modinfo if x.startswith(b'vermagic=')]
  assert len(modes)==1 and modes[0].startswith('vermagic='+release+' ') and 'modversions' in modes[0],(p,modes)
  crcs=sect[b'__version_ext_crcs'];names=sect[b'__version_ext_names'].rstrip(b'\0').split(b'\0')
  assert crcs and len(crcs)==4*len(names) and len(set(names))==len(names) and all(names),(p,len(crcs),len(names))
  exact=dict(zip(names,struct.unpack('<'+'I'*len(names),crcs)))
  for name,v in exact.items():assert sym.get(name)==v,(p,name,hex(v),sym.get(name))
  basic=sect.get(b'__versions',b'');assert len(basic)%64==0,p
  for i in range(0,len(basic),64):
   v=struct.unpack_from('<Q',basic,i)[0];name=basic[i+8:i+64].split(b'\0')[0]
   assert exact.get(name)==v,(p,name,hex(v))
  report.append(dict(kind=label,module=str(p.relative_to(root)),sha256=sha,vermagic=modes[0],ext_crc=len(exact),basic_crc=len(basic)//64))
  print('CRC PASS',p.name,len(exact),len(basic)//64)
print('MODULE ABI PASS',len(report),'extended CRC records',sum(x['ext_crc'] for x in report),'ram CRC records',sum(x['ext_crc'] for x in report if x['kind']=='ram_boot'))
(root/'module-abi-evidence.json').write_text(json.dumps(dict(release=release,modules=report),indent=2)+'\n')
