#!/usr/bin/env python3
"""Reproduce exact retained R11 core, then compile canonical R12 AGC overlay.
Only local isolated output; no vendor/device writes or private-key use.
"""
import argparse,hashlib,json,re,shlex,shutil,subprocess,tarfile
from pathlib import Path
from mesonbuild.scripts.depfixer import fix_rpath
p=argparse.ArgumentParser(description=__doc__)
for x in ('build','source','agc','retained','yaml-tar','ndk-bin','ninja','out'):
 p.add_argument('--'+x,type=Path,required=True)
a=p.parse_args()
b=a.build.resolve();src=a.source.resolve();agc=a.agc.resolve();old=a.retained.resolve();out=a.out.resolve();ndk=a.ndk_bin.resolve();ninja=a.ninja.resolve()
assert not out.exists(),out
out.mkdir(parents=True)
def sha(f):return hashlib.sha256(Path(f).read_bytes()).hexdigest()
def run(cmd,**kw):return subprocess.run([str(x) for x in cmd],check=True,**kw)
def matches(f,pin):assert sha(f)==pin,(f,sha(f))
pins={
'libcamera.so':'78a3875103361d03bf6ae0d3d89846a609d350c7d658703f17b2148ce14392b0',
'camera.msmnile.so':'f2b6f7dca9b45b0bf0ac0b51882dd4c8854e10db364876f8a4b749e7d8a4766d',
'ipa_soft_simple.so':'5fa51c1a734ce33f13204b299e4a19893c6187f3b62c4cac0c6538b6b4b2ab5e',
'ipa_soft_simple.so.sign':'0e1e9fc495b38e837cfa345e05e94fe8c23d361907dd11708d02740a7c839214',
'libcamera-base.so':'db0dc3c0e01431a284ca9d7391bf16df654e0162b7838582a378af563c0df29d',
'libcrypto.so':'ba2c136138784fbd59f5f3e8eae3a2af510ff3777ff4fb43c1b4bf92ccf5b73e',
'libc++_shared.so':'f9992c4ba6b7c5a716e3a202fceb1ce029d6a2b0605838ac6b3219f489dd7970'}
for f,h in pins.items():matches(old/f,h)
oldbytes=(old/'libcamera.so').read_bytes()
derprefix=bytes.fromhex('30820122300d06092a864886f70d01010105000382010f00')
derpin='2d8fa66c3c4bd95be0d2b34e729b11e8ae16f41de2fe67bd368e23e0e1be0ff6'
keys=[oldbytes[m.start():m.start()+294] for m in re.finditer(re.escape(derprefix),oldbytes)]
keys=[k for k in keys if hashlib.sha256(k).hexdigest()==derpin]
assert len(keys)==1
der=keys[0];(out/'original-public.der').write_bytes(der)
run(['openssl','pkey','-pubin','-inform','DER','-in',out/'original-public.der','-out',out/'original-public.pem'])
run(['openssl','dgst','-sha256','-verify',out/'original-public.pem','-signature',old/'ipa_soft_simple.so.sign',old/'ipa_soft_simple.so'])
patch=agc/'0001-flame-physical-agc-association.patch'
matches(patch,'1291e3190769a070637544af0cd845b2d178ff0ce9cda2cbce528f7ffe206b2e')
files=['include/libcamera/internal/delayed_controls.h','src/libcamera/delayed_controls.cpp','src/libcamera/v4l2_device.cpp','src/libcamera/pipeline/simple/simple.cpp']
work=out/'work'
for f in files:
 dest=work/f;dest.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(src/f,dest)
run(['git','apply','--check',patch],cwd=work);run(['git','apply',patch],cwd=work)
db=json.loads((b/'compile_commands.json').read_text())
obj=out/'obj';obj.mkdir()
edits={}
for f in files[1:]:
 records=[x for x in db if x['file'].endswith('/'+f)]
 assert len(records)==1,(f,len(records))
 rec=records[0];cmd=shlex.split(rec['command'])
 name=Path(f).name;target=obj/(name+'.o')
 for k in ('-o','-MQ'):cmd[cmd.index(k)+1]=str(target)
 cmd[cmd.index('-MF')+1]=str(obj/(name+'.d'))
 cmd[cmd.index('-c')+1]=str(work/f)
 cmd[1:1]=['-I'+str(work/'include'),'-I'+str(src/Path(f).parent),
            '-ffile-prefix-map='+str(work)+'=../src/libcamera-r12-agc']
 log=obj/(name+'.log')
 with log.open('w') as fd:run(cmd,cwd=rec['directory'],stdout=fd,stderr=subprocess.STDOUT)
 key=f.removeprefix('src/libcamera/').replace('/','_')+'.o'
 edits[key]=target
 expected={
        'delayed_controls.cpp.o':'69d7ab851f9db999036f79675681af0af2f08faa8699de10e4403700fbdd2dd1',
        'v4l2_device.cpp.o':'327b15a8b84b77c2a3d474e6fa0886c8c93a9356d415b7324c8aaa72ca3d4fa4',
        'pipeline_simple_simple.cpp.o':'317cb1e27f6a1206fad6087b5750b2a3eadb6e995a7ca52004e1a85931fa583c'}
 matches(target,expected[key])
 print('PASS target compile',name,sha(target),flush=True)
# Build byte-equivalent libyaml source, only canonical __FILE__ paths differ.
matches(a.yaml_tar,'fa240dbf262be053f3898006d502d514936c818e422afdcf33921c63bed9bf2e')
yd=out/'yaml';yd.mkdir()
with tarfile.open(a.yaml_tar) as t:t.extractall(yd,filter='data')
ys=yd/'libyaml-0.2.5';yobj=out/'yaml-obj';yobj.mkdir()
yamlnames='api dumper emitter loader parser reader scanner writer'.split()
for name in yamlnames:
 run([ndk/'aarch64-linux-android35-clang','-O2','-fPIC','-I'+str(ys/'include'),
      '-ffile-prefix-map='+str(ys)+'=../src/third_party/libyaml-0.2.5',
      '-DYAML_VERSION_MAJOR=0','-DYAML_VERSION_MINOR=2','-DYAML_VERSION_PATCH=5',
      '-DYAML_VERSION_STRING="0.2.5"','-c',ys/'src'/(name+'.c'),'-o',yobj/(name+'.o')])
yaml=yobj/'libyaml.a'
run([ndk/'llvm-ar','rcs',yaml,*[yobj/(n+'.o') for n in yamlnames]])
matches(yaml,'e56c444ccdf33ef8e9d0c9da39b71b247287fe8262b4aac979faa9a073c0cfd7')
cmd=shlex.split(subprocess.check_output([str(ninja),'-t','commands','src/libcamera/libcamera.so'],cwd=b,text=True).splitlines()[-1])
# Initial exact baseline closure uses the historic unused linker path string.
# Read it from the actual pinned old binary, never publish a private path.
rpaths=re.findall(br'\$ORIGIN/base:[^\x00]+:/\x00',oldbytes)
assert len(rpaths)==1
baseline_rpath=rpaths[0][:-1].decode()
def release(c,dest,canonical):
 c=c[:];c[c.index('-o')+1]=str(dest)
 for i,t in enumerate(c):
  if Path(t).name=='libcamera-base.so':c[i]=str(old/'libcamera-base.so')
  if Path(t).name=='libcrypto.so':c[i]=str(old/'libcrypto.so')
  if t.startswith('-Wl,-rpath,'):
   c[i]='-Wl,-rpath,'+('$ORIGIN/base:/vendor/lib64:/' if canonical else baseline_rpath)
 run(c,cwd=b)
 def entries():return re.findall(r'\((?:RUNPATH|RPATH)\).*?\[([^\]]*)\]',subprocess.check_output(['readelf','-d',str(dest)],text=True))
 if entries():fix_rpath(str(dest),{e.encode() for r in entries() for e in r.split(':')},'','',{},False)
 assert not entries()
 run([ndk/'llvm-strip','--strip-unneeded',dest])
 print('linked',dest.name,sha(dest),dest.stat().st_size,flush=True)
 return sha(dest)
assert release(cmd,out/'baseline-relinked.so',False)==pins['libcamera.so'],'original base byte equality FAILED'
used=set()
for i,t in enumerate(cmd):
 name=Path(t).name
 if name in edits:cmd[i]=str(edits[name]);used.add(name)
 if name=='libyaml.a':cmd[i]=str(yaml)
assert used==edits.keys()
new=out/'libcamera.so'
hs=release(cmd,new,True);d=new.read_bytes()
assert hs=="745898efb71a28d61a1c55fc154e527bee2d02253f411d5c99c58bbe23e6be44", "canonical candidate exact SHA mismatch"
assert new.stat().st_size==1398352,"canonical candidate size mismatch"
assert d.count(der)==1,'changed embedded public key'
assert b'/workspace/' not in d and b'/tmp/' not in d and str(out).encode() not in d, 'private source build paths found'
receipt={'format':'Flame reconstructed original AGC source / canonical file metadata',
         'baseline_sha256':sha(out/'baseline-relinked.so'),'candidate_sha256':hs,
         'candidate_bytes':new.stat().st_size,'agc_patch_sha256':sha(patch),
         'target_object_sha256':{n:sha(f) for n,f in edits.items()},
         'yaml_archive_sha256':sha(yaml),'signed_ipa_sha256':pins['ipa_soft_simple.so'],
         'public_der_sha256':derpin,'raw_capability_change':False,
         'phone_qualification':False}
(out/'receipt.json').write_text(json.dumps(receipt,indent=2,sort_keys=True)+'\n')
print('PASS isolated relink, exact old baseline and original key, no private candidate paths')
