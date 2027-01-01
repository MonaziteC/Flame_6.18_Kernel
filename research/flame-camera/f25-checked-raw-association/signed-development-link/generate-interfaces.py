#!/usr/bin/env python3
"""Generate the exact pinned SoftISP v1 Mojo interfaces in isolation.
Use pinned existing libcamera Mojo/Jinja bytecode and Python host deps.
"""
import argparse,os,shutil,subprocess,sys
from pathlib import Path
p=argparse.ArgumentParser(description=__doc__)
for n in ('base-source','candidate-source','android-build','python-deps','out'):
 p.add_argument('--'+n,type=Path,required=True)
a=p.parse_args()
base=a.base_source.resolve();candidate=a.candidate_source.resolve();android=a.android_build.resolve();out=a.out.resolve()
assert not out.exists();out.mkdir(parents=True)
ms=out/'mojom-source';rel=Path('include/libcamera/ipa')
(ms/rel).mkdir(parents=True);(out/rel).mkdir(parents=True)
shutil.copyfile(base/rel/'core.mojom',ms/rel/'core.mojom')
shutil.copyfile(candidate/rel/'soft.mojom',ms/rel/'soft.mojom')
shutil.copyfile(android/rel/'core.mojom-module',out/rel/'core.mojom-module')
env={**os.environ,'PYTHONPATH':str(base/'utils/codegen')+os.pathsep+str(a.python_deps.resolve()),'PYTHONDONTWRITEBYTECODE':'1'}
g=base/'utils/codegen/ipc'
def run(*args):subprocess.run([sys.executable,*map(str,args)],cwd=out,env=env,check=True)
run(g/'parser.py','--output-root',out,'--input-root',ms,'--mojoms',ms/rel/'soft.mojom')
for kind,dest in (
 ('header',rel/'soft_ipa_interface.h'),('serializer',rel/'soft_ipa_serializer.h'),('proxy_h',rel/'soft_ipa_proxy.h'),
 ('proxy_cpp',Path('src/libcamera/proxy/soft_ipa_proxy.cpp')),
 ('proxy_worker',Path('src/libcamera/proxy/worker/soft_ipa_proxy_worker.cpp'))):
 (out/dest).parent.mkdir(parents=True,exist_ok=True)
 run(g/'generate.py','generate','-g','libcamera','--bytecode_path',android/'utils/codegen/ipc','--libcamera_generate_'+kind,'--libcamera_output_path='+str(dest),'./'+str(rel/'soft.mojom-module'))
