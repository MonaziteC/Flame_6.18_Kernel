#!/usr/bin/env python3
"""Read-only AArch64 module ELF ABI audit for both basic and extended versions."""
from pathlib import Path
import hashlib,json,os,struct,sys
import argparse
a=argparse.ArgumentParser();a.add_argument('--old-out',type=Path,required=True);a.add_argument('--out',type=Path,required=True);a.add_argument('--ext',type=Path,required=True);a.add_argument('--report',type=Path,required=True);args=a.parse_args();out=args.out.resolve();ext=args.ext.resolve();old=args.old_out.resolve()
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
expected='6.18.39-4k-g3dd93d5f1d92-dirty-f25-r7'
release=(out/'include/config/kernel.release').read_text().strip()
assert release==expected,release
old_order={str(p.relative_to(old)) for p in old.rglob('*.ko')}
# Strictly match the pinned previous exports (name, CRC, export type, namespace, module).
def symtab(p):return {tuple(l.split()) for l in p.read_text().splitlines() if l.strip()}
assert symtab(old/'Module.symvers')==symtab(out/'Module.symvers'),'export signatures/paths changed'
new_order={str(p.relative_to(out)) for p in out.rglob('*.ko')}
assert old_order==new_order,(sorted(old_order-new_order),sorted(new_order-old_order))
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
  assert (out/'.config').read_text().find('CONFIG_BASIC_MODVERSIONS=y') >= 0
  assert b'__version_ext_crcs' not in sect and b'__version_ext_names' not in sect
  basic=sect[b'__versions']; assert basic and len(basic)%64==0,p
  exact={}
  for i in range(0,len(basic),64):
   v=struct.unpack_from('<Q',basic,i)[0];name=basic[i+8:i+64].split(b'\0')[0]
   assert name and name not in exact and sym.get(name)==v,(p,name,hex(v),sym.get(name))
   exact[name]=v
  report.append(dict(kind=label,module=str(p.relative_to(out if label=='in_tree' else ext)),sha256=sha,vermagic=modes[0],ext_crc=0,basic_crc=len(basic)//64))
  print('CRC PASS',p.name,len(exact),len(basic)//64)
print('MODULE ABI PASS',len(report),'basic CRC records',sum(x['basic_crc'] for x in report),'ram CRC records',sum(x['basic_crc'] for x in report if x['kind']=='ram_boot'))
args.report.write_text(json.dumps(dict(release=release,modules=report),indent=2)+'\n')
