#!/usr/bin/env python3
"""Build final R11 installer scripts from reviewed R10 sources and actual R11 pins."""
from pathlib import Path
import argparse, hashlib, json, re
H=lambda b:hashlib.sha256(b).hexdigest()
hex64=lambda s:bool(re.fullmatch('[0-9a-f]{64}',s))
R10_SHA='7eba7198b0a3dc5a881942973bba11bfc629b4951b2e2385728ede658720bcb4'
R10_NAME='vendor_Flame_R23-F25-Camera-SSC-R10-RECOVERY-DIAGNOSTIC.img'
R10_RAM='a7d97ce5f8a4610b146ad7cad0d8f3414df89f7d3a4953fc566907d7fe8e920b'
R10_COMMON='6da4dafb7dccb05d4930bc3cf1397cdd7a7427ad26b08e004650a9e733467ecd'
def main():
 ap=argparse.ArgumentParser()
 ap.add_argument('--r10',type=Path,required=True);ap.add_argument('--out',type=Path,required=True)
 ap.add_argument('--release',required=True);ap.add_argument('--vendor-name',required=True)
 ap.add_argument('--vendor-sha',required=True);ap.add_argument('--delta-sha',required=True)
 ap.add_argument('--delta-bytes',type=int,required=True); a=ap.parse_args()
 assert a.release=='6.18.39-4k-g3dd93d5f1d92-dirty-f25-r11-ssc-venus'
 assert re.fullmatch(r'vendor_Flame_R23-F25-Camera-SSC-R11-[A-Z0-9-]+\.img',a.vendor_name)
 assert hex64(a.vendor_sha) and hex64(a.delta_sha) and 0<a.delta_bytes and a.delta_bytes%4100==0
 assert H((a.r10/'Common.ps1').read_bytes())==R10_COMMON
 for name,sha in {'Flash.ps1':'aed4d434addf83a75771b36872b1696659373ea689b192003890d7ad6add4dce','Boot.ps1':'9e73648309e2c98768e11b1c5919cd58e27d68dbff3d4014ecffbb4283bcbe39','01-Flash-R10.cmd':'25abd3d37dabbbc218b6e884ef5975c3a487216126b2d7d4b73544106e635408','02-Boot-R10.cmd':'b78db4bcd8530a0e5616d1a015a7d6113ca8a233d4d72482431dc876081fbee3','Restore-R9.cmd':'4af605055fdb81feb983ad88d6b716a8dcfce057312030d79095ff29b3c284fa'}.items():
  assert H((a.r10/name).read_bytes())==sha,name
 kit={}
 for n in ('1-loader.img','2-ram.img'):
  b=(a.out/'kit'/n).read_bytes();kit[n]={'bytes':len(b),'sha256':H(b)}
 assert kit['1-loader.img']['sha256']=='0d59ef26bbf70e63d68a53dd1d30cab0590c1a7315c6183d2a0a216bb731badc'
 assert kit['2-ram.img']['sha256']!=R10_RAM
 lock=dict(format=1,status='R11_DIAGNOSTIC_LOCKED',kernel_release=a.release,vendor=dict(bytes=941215744,sha256=a.vendor_sha),sources={'R10':dict(sha256=R10_SHA,delta_sha256=a.delta_sha,delta_bytes=a.delta_bytes,records=a.delta_bytes//4100)},kit=kit)
 lb=(json.dumps(lock,indent=2)+'\n').encode();(a.out/'release-lock.json').write_bytes(lb)
 s=(a.r10/'Common.ps1').read_text().replace('R10','R11').replace('r10','r11').replace('R9','R10').replace('r9','r10')
 s=s.replace('vendor_Flame_R23-F25-Camera-SSC-R11-RECOVERY-DIAGNOSTIC.img',a.vendor_name)
 s=re.sub(r"\$script:FinalLockSHA = '[0-9a-f]{64}'",f"$script:FinalLockSHA = '{H(lb)}'",s,count=1)
 # use exact target variable, not broad literal substitution
 s=re.sub(r"\$script:VendorSHA = '[0-9a-f]{64}'",f"$script:VendorSHA = '{a.vendor_sha}'",s,count=1)
 s=re.sub(r"\$script:Sources = @\{.*?\n\}",f"$script:Sources = @{{\n    R10 = @{{ Hash='{R10_SHA}'; Name='{R10_NAME}'; Delta='r10-to-r11.delta.bin'; DeltaHash='{a.delta_sha}'; DeltaBytes={a.delta_bytes}; Records={a.delta_bytes//4100} }}\n}}",s,count=1,flags=re.S)
 s=s.replace('b4daad5d3c4dca43475d2e6c00bf8cb5fd3d2f091aee3ffddc336a46b137ba7e',R10_RAM)
 assert a.vendor_name in s and R10_NAME in s and H(lb) in s and R10_RAM in s and 'R9' not in s and 'r9' not in s
 assert 'r10-to-r11.delta.bin' in s and "Assert-Fields $lock.sources @('R10')" in s
 (a.out/'Common.ps1').write_text(s,encoding='utf-8')
 flash=(a.r10/'Flash.ps1').read_text().replace('R10','R11').replace('R9','R10')
 assert "ValidateSet('R10')" in flash and 'FLASH-F25-CAMSSC-R11-DIAGNOSTIC' in flash
 (a.out/'Flash.ps1').write_text(flash,encoding='utf-8')
 (a.out/'Boot.ps1').write_text((a.r10/'Boot.ps1').read_text().replace('R10','R11'),encoding='utf-8')
 for n in ('01-Flash','02-Boot'):(a.out/f'{n}-R11.cmd').write_bytes((a.r10/f'{n}-R10.cmd').read_bytes())
 r=(a.r10/'Restore-R9.cmd').read_bytes().replace(b'R9',b'R10');assert b'-Restore R10' in r;(a.out/'Restore-R10.cmd').write_bytes(r)
 print('release-lock',H(lb),'Common',H((a.out/'Common.ps1').read_bytes()))
if __name__=='__main__':main()
