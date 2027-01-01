#!/usr/bin/env python3
"""Compile actual Flame checked IPA/core/worker objects from pinned Meson
commands, retaining existing flags and avoiding private filename strings."""
import argparse,concurrent.futures,json,pathlib,shlex,subprocess,sys
P=pathlib.Path
p=argparse.ArgumentParser(description=__doc__)
for n in ('base-source','candidate-source','canonical-physical','android-build','generated-build','out'):
 p.add_argument('--'+n,type=P,required=True)
a=p.parse_args()
base=a.base_source.resolve();candidate=a.candidate_source.resolve();can=a.canonical_physical.resolve()
android=a.android_build.resolve();gen=a.generated_build.resolve();out=a.out.resolve()
assert not out.exists();out.mkdir(parents=True)
entries=[]
for rec in json.loads((android/'compile_commands.json').read_text()):
 rel=(android/rec['file']).resolve()
 if str(rel).startswith(str(base)+'/'):
  r=rel.relative_to(base)
  if not (str(r).startswith(('src/ipa/simple/','src/ipa/libipa/')) or str(r) in ('src/libcamera/software_isp/software_isp.cpp','src/libcamera/pipeline/simple/simple.cpp')):continue
  source=candidate/r if (candidate/r).is_file() else rel
  if str(r)=='src/libcamera/pipeline/simple/simple.cpp':assert source!=rel
 elif str(rel).startswith(str(android)+'/') and rel.name in ('soft_ipa_proxy.cpp','soft_ipa_proxy_worker.cpp'):
  r=rel.relative_to(android);source=gen/r
 else:continue
 name=str(r).replace('/','_')+'.o'
 entries.append((rec,source,name,True))
 if str(r)=='src/libcamera/software_isp/software_isp.cpp':
  entries.append((rec,source,name+'.default.o',False))
assert len(entries)==28,len(entries)
def run(ent):
 rec,source,name,checked=ent
 args=shlex.split(rec['command'])
 tool=P(args[0]).resolve().parent.parent
 prefix=[f'-ffile-prefix-map={f}={to}' for f,to in (
  (candidate,'../src/libcamera-r16-checked'),(base,'../src/libcamera-r9'),
  (gen,'.'),(android,'.'),(can,'../src/libcamera-r13-physical'),
  (tool,'/toolchain/android-ndk-r28c'))]
 include=['-I'+str(x) for x in (gen/'include',gen/'include/libcamera/ipa',candidate/'include',
   candidate/'src/ipa',candidate/'src/ipa/simple',base/'src/libcamera/software_isp',
   base/'src/ipa/simple/algorithms',can/'include',base/'src/libcamera/pipeline/simple')]
 args[1:1]=prefix+include+(['-DFLAME_CHECKED_RAW_ISP=1'] if checked else [])
 dst=out/name
 for k in ('-MQ','-MF','-o'):
  i=args.index(k);args[i+1]=str(dst)+('.d' if k=='-MF' else '')
 args[args.index('-c')+1]=str(source)
 proc=subprocess.run(args,cwd=android,capture_output=True)
 (out/(name+'.log')).write_bytes(proc.stdout+proc.stderr)
 print(('PASS' if proc.returncode==0 else 'FAIL'),name,flush=True)
 if proc.returncode:print((proc.stdout+proc.stderr).decode(errors='replace')[-6000:],flush=True)
 return proc.returncode
with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:results=list(pool.map(run,entries))
sys.exit(any(results))
