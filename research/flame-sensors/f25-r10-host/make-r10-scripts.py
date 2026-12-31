#!/usr/bin/env python3
"""Finalize R10 host install scripts from exact reviewed R9 templates and R10 hashes."""
from pathlib import Path
import argparse, json, hashlib, re
def sha(b):return hashlib.sha256(b).hexdigest()
def valid(s):return re.fullmatch('[0-9a-f]{64}',s) is not None
def write(p,s):p.write_bytes(s.encode('utf-8'))
def main():
 ap=argparse.ArgumentParser();ap.add_argument('--r9',type=Path,required=True);ap.add_argument('--out',type=Path,required=True);ap.add_argument('--release',required=True);ap.add_argument('--vendor-sha',required=True);ap.add_argument('--delta-sha',required=True);ap.add_argument('--delta-bytes',type=int,required=True);q=ap.parse_args()
 assert q.release=='6.18.39-4k-g3dd93d5f1d92-dirty-f25-r10-ssc-venus'
 assert valid(q.vendor_sha) and valid(q.delta_sha) and 0<q.delta_bytes and q.delta_bytes%4100==0
 assert q.out.exists() and (q.out/'kit').is_dir()
 r9='f87912ca40bccb2f6b686c189f8ae05501c944bbe681c9233b17946755e27fe9'
 name='vendor_Flame_R23-F25-Camera-SSC-R9-DIAGNOSTIC.img'; dest='vendor_Flame_R23-F25-Camera-SSC-R10-RECOVERY-DIAGNOSTIC.img'
 files={}
 for n in ('1-loader.img','2-ram.img'):
  b=(q.out/'kit'/n).read_bytes();files[n]={'bytes':len(b),'sha256':sha(b)}
 assert files['1-loader.img']['sha256']=='0d59ef26bbf70e63d68a53dd1d30cab0590c1a7315c6183d2a0a216bb731badc'
 assert files['2-ram.img']['sha256']!='b4daad5d3c4dca43475d2e6c00bf8cb5fd3d2f091aee3ffddc336a46b137ba7e'
 src={'sha256':r9,'delta_sha256':q.delta_sha,'delta_bytes':q.delta_bytes,'records':q.delta_bytes//4100}
 lock={'format':1,'status':'R10_DIAGNOSTIC_LOCKED','kernel_release':q.release,'vendor':{'bytes':941215744,'sha256':q.vendor_sha},'sources':{'R9':src},'kit':files}
 lb=(json.dumps(lock,indent=2)+'\n').encode()
 (q.out/'release-lock.json').write_bytes(lb)
 common=(q.r9/'Common.ps1').read_text()
 common=common.replace('R9','R10').replace('r9','r10').replace('vendor_Flame_R23-F25-Camera-SSC-R10-DIAGNOSTIC.img',dest)
 common=re.sub(r"\$script:FinalLockSHA = '[0-9a-f]{64}'",f"$script:FinalLockSHA = '{sha(lb)}'",common,count=1)
 common=re.sub(r"\$script:VendorSHA = '[0-9a-f]{64}'",f"$script:VendorSHA = '{q.vendor_sha}'",common,count=1)
 common=re.sub(r"\$script:Sources = @\{.*?\n\}",f"$script:Sources = @{{\n    R9 = @{{ Hash='{r9}'; Name='{name}'; Delta='r9-to-r10.delta.bin'; DeltaHash='{q.delta_sha}'; DeltaBytes={q.delta_bytes}; Records={q.delta_bytes//4100} }}\n}}",common,count=1,flags=re.S)
 common=common.replace("@('R7','R8')","@('R9')").replace("@('R8','R7')","@('R9')").replace("R7 or R8","R9").replace("Old R7 RAM","Old R9 RAM").replace("4bdd74448adb1ab9a36cabdadeaf0f81efa1ce8c84d71b1c598c11f25cdeb5c8","b4daad5d3c4dca43475d2e6c00bf8cb5fd3d2f091aee3ffddc336a46b137ba7e")
 assert f"'{dest}'" in common and f"'{name}'" in common and sha(lb) in common and "R7" not in common and "R8" not in common
 write(q.out/'Common.ps1',common)
 flash=(q.r9/'Flash.ps1').read_text().replace('R9','R10').replace("'R7','R8'","'R9'").replace('original R7 RAM','original R9 RAM').replace('old R7 matched','old R9 matched')
 assert "ValidateSet('R9')" in flash and 'FLASH-F25-CAMSSC-R10-DIAGNOSTIC' in flash
 write(q.out/'Flash.ps1',flash)
 write(q.out/'Boot.ps1',(q.r9/'Boot.ps1').read_text().replace('R9','R10'))
 for name2 in ('01-Flash','02-Boot'):
  (q.out/(name2+'-R10.cmd')).write_bytes((q.r9/(name2+'-R9.cmd')).read_bytes())
 raw=(q.r9/'Restore-R8.cmd').read_bytes().replace(b'R8',b'R9');assert b'-Restore R9' in raw
 (q.out/'Restore-R9.cmd').write_bytes(raw)
 print('release-lock SHA',sha(lb))
 print('target',dest)
if __name__=='__main__':main()
