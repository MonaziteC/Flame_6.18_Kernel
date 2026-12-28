#!/usr/bin/env python3
"""Generate exact Android17 graphics NDK ABI from official frozen AIDL."""
import argparse,os,subprocess,pathlib
P=pathlib.Path;p=argparse.ArgumentParser()
p.add_argument('--api-root',required=True,type=P);p.add_argument('--sdk-aidl',required=True,type=P)
p.add_argument('--out',required=True,type=P);p.add_argument('--hash-gen',required=True,type=P)
a=p.parse_args();root=a.api_root.resolve();dest=a.out.resolve();dest.mkdir(parents=True,exist_ok=False)
env=os.environ.copy();env['LD_LIBRARY_PATH']=str(a.sdk_aidl.resolve().parent)
modules=[
 ('common-V2',2,[],'c32ddfdeb69c6e4a8a45519e6f9a39c4b66fd99f'),
 ('graphics-common-V7',7,['common-V2'],'83e58c8276ecf8c32a567b3830cd4d1c0b43bfdb'),
 ('drm-common-V1',1,[],'1b5e9159609b3aa05e2c7158f3a1488fda2250d1'),
 ('composer3-V5',5,['graphics-common-V7','common-V2','drm-common-V1'],'07c2ff93a65553c0f274ab0f688fd55f42402fac'),
]
for name,v,deps,expected in modules:
 api=root/name;assert (api/'.hash').read_text().splitlines()[-1]==expected
 chk=dest/(name+'.hash');chk.write_text('')
 subprocess.run(['bash',str(a.hash_gen),str(api),str(v-1) if v>1 else 'latest-version',str(chk)],check=True)
 assert chk.read_text().strip()==expected
 files=sorted(api.rglob('*.aidl'));loc=dest/name;loc.mkdir();(loc/'include').mkdir();(loc/'src').mkdir()
 args=['-p'+str(dest/d/'preprocessed.aidl') for d in deps];aidl=str(a.sdk_aidl.resolve())
 subprocess.run([aidl,'--preprocess',str(loc/'preprocessed.aidl'),'--structured','--stability=vintf',*args,'-I'+str(api),*map(str,files)],env=env,check=True)
 subprocess.run([aidl,'--lang=ndk','--structured','--stability=vintf','--version='+str(v),'--hash='+expected,
   '--min_sdk_version=34' if name=='composer3-V5' else '--min_sdk_version=29','--omit_invocation',*args,'-I'+str(api),'-h',str(loc/'include'),'-o',str(loc/'src'),*map(str,files)],env=env,check=True)
 print(name,expected,'verified',len(files),'AIDL')
