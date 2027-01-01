#!/usr/bin/env python3
"""Reproduce the isolated Flame paired IPA/core development link.
No device IO, no original private key, no automatic publication.
Run with pinned target toolchain and Meson Python tooling on PYTHONPATH.
"""
import argparse,hashlib,json,os,re,shlex,stat,subprocess
from pathlib import Path
from mesonbuild.scripts.depfixer import fix_rpath
p=argparse.ArgumentParser(description=__doc__)
for n in ('source','android-build','canonical','retained','objects','neon-object','r15-elf','ndk-bin','key','out'):
 p.add_argument('--'+n,type=Path,required=True)
a=p.parse_args()
source=a.source.resolve(); b=a.android_build.resolve(); can=a.canonical.resolve(); old=a.retained.resolve(); obj=a.objects.resolve(); neon=a.neon_object.resolve(); r15=a.r15_elf.resolve(); ndk=a.ndk_bin.resolve()
assert not a.key.is_symlink()
key=a.key.resolve(); out=a.out.resolve()
assert out!=key and out not in key.parents and not out.exists()
out.mkdir(mode=0o700,parents=True)
sha=lambda f:hashlib.sha256(f.read_bytes()).hexdigest()
pins={can/'libcamera.so':'745898efb71a28d61a1c55fc154e527bee2d02253f411d5c99c58bbe23e6be44',
      r15:'de845a9ed60b572fb2ed8f9770d915e598d163765f2fceb6bb399e4f91dbd837',
      can/'obj/delayed_controls.cpp.o':'69d7ab851f9db999036f79675681af0af2f08faa8699de10e4403700fbdd2dd1',
      can/'obj/v4l2_device.cpp.o':'327b15a8b84b77c2a3d474e6fa0886c8c93a9356d415b7324c8aaa72ca3d4fa4',
      can/'obj/simple.cpp.o':'317cb1e27f6a1206fad6087b5750b2a3eadb6e995a7ca52004e1a85931fa583c',
      can/'yaml-obj/libyaml.a':'e56c444ccdf33ef8e9d0c9da39b71b247287fe8262b4aac979faa9a073c0cfd7',
      old/'libcamera-base.so':'db0dc3c0e01431a284ca9d7391bf16df654e0162b7838582a378af563c0df29d',
      old/'libcrypto.so':'ba2c136138784fbd59f5f3e8eae3a2af510ff3777ff4fb43c1b4bf92ccf5b73e',
      old/'ipa_soft_simple.so':'5fa51c1a734ce33f13204b299e4a19893c6187f3b62c4cac0c6538b6b4b2ab5e',
      old/'ipa_soft_simple.so.sign':'0e1e9fc495b38e837cfa345e05e94fe8c23d361907dd11708d02740a7c839214',
      can/'original-public.der':'2d8fa66c3c4bd95be0d2b34e729b11e8ae16f41de2fe67bd368e23e0e1be0ff6',
      neon:'a24443db30bac0dbaad5a316d81d489300106a333570709cf60f26f167ea220b'}
for f,h in pins.items():assert sha(f)==h,(f,sha(f),h)
txt=(b/'build.ninja').read_text().splitlines()
def run(*a,**kw):subprocess.run([str(x) for x in a],cwd=b,check=True,**kw)
def rule(target):
 i=next(i for i,s in enumerate(txt) if s.startswith('build '+target+': '))
 _,_,r=txt[i].partition(': ');kind,_,r=r.partition(' ')
 assert kind in ('cpp_LINKER','STATIC_LINKER')
 return kind,shlex.split(r.split(' |',1)[0]),shlex.split(txt[i+1].split(' = ',1)[1].replace('$$','$'))
def dyn(f):return subprocess.check_output(['readelf','-d',f],text=True)
def fix(f):
 paths=re.findall(r'\((?:RUNPATH|RPATH)\).*?\[([^\]]*)\]',dyn(f))
 if paths:fix_rpath(str(f),{e.encode() for r in paths for e in r.split(':')},'','',{},False)
 assert not re.findall(r'\((?:RUNPATH|RPATH)\).*?\[([^\]]*)\]',dyn(f))
 run(ndk/'llvm-strip','--strip-unneeded',f);return sha(f)
def link(target,dest,replace):
 kind,inputs,args=rule(target);assert kind=='cpp_LINKER';used=[]
 def sub(t):
  n=Path(t).name
  if n in replace:used.append(n);return str(replace[n])
  if n=='libcamera-base.so':return str(old/n)
  if n=='libcrypto.so':return str(old/n)
  if n=='libyaml.a':return str(can/'yaml-obj/libyaml.a')
  if t.startswith('-Wl,-rpath,'):
   return '-Wl,-rpath,$ORIGIN/base:/vendor/lib64:/' if target=='src/libcamera/libcamera.so' else '-Wl,-rpath,/vendor/lib64'
  return t
 ins=[sub(t) for t in inputs];opts=[sub(t) for t in args]
 assert set(used)==set(replace)
 if target.endswith('ipa_soft_simple.so'):
  opts=[x.replace('--allow-shlib-undefined','--no-undefined') for x in opts]
 run(ndk/'aarch64-linux-android35-clang++','-o',dest,*ins,*opts)
 h=fix(dest);print('LINK',dest.name,h,dest.stat().st_size,flush=True);return h
base_rep={'delayed_controls.cpp.o':can/'obj/delayed_controls.cpp.o','v4l2_device.cpp.o':can/'obj/v4l2_device.cpp.o','pipeline_simple_simple.cpp.o':can/'obj/simple.cpp.o','software_isp_flame_bgr_nv12.cpp.o':neon}
core='src/libcamera/libcamera.so';ref=out/'reference-r15.so'
assert link(core,ref,base_rep)==pins[r15] and ref.read_bytes()==r15.read_bytes()
# A fresh private development key, never the existing production key. Keep
# outside source/artifact trees; new key => new signed byte identity.
if not key.exists():
 assert key.parent.is_dir() and stat.S_IMODE(key.parent.stat().st_mode)&0o077==0
 before=os.umask(0o077)
 try:run(source/'utils/gen-ipa-priv-key.sh',key,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
 finally:os.umask(before)
assert key.is_file() and stat.S_IMODE(key.stat().st_mode)==0o600
pub=out/'development-public.pem';der=out/'development-public.der'
run('openssl','pkey','-in',key,'-pubout','-out',pub)
run('openssl','pkey','-in',key,'-pubout','-outform','DER','-out',der)
assert sha(der)!=pins[can/'original-public.der']
run(source/'utils/codegen/gen-ipa-pub-key.py',key,source/'src/libcamera/ipa_pub_key.cpp.in',out/'ipa_pub_key.cpp')
r=next(x for x in json.loads((b/'compile_commands.json').read_text()) if x['file']=='src/libcamera/ipa_pub_key.cpp')
cmd=shlex.split(r['command'])
for k in ('-MQ','-MF','-o'):
 i=cmd.index(k);cmd[i+1]=str(out/'ipa_pub_key.o')+('.d' if k=='-MF' else '')
cmd[cmd.index('-c')+1]=str(out/'ipa_pub_key.cpp');run(*cmd)
rep=base_rep|{'pipeline_simple_simple.cpp.o':obj/'src_libcamera_pipeline_simple_simple.cpp.o',
 'software_isp_software_isp.cpp.o':obj/'src_libcamera_software_isp_software_isp.cpp.o',
 'meson-generated_.._proxy_soft_ipa_proxy.cpp.o':obj/'src_libcamera_proxy_soft_ipa_proxy.cpp.o',
 'meson-generated_.._ipa_pub_key.cpp.o':out/'ipa_pub_key.o'}
candidate=out/'libcamera.so';default=out/'libcamera-default.so'
link(core,candidate,rep)
link(core,default,rep|{'software_isp_software_isp.cpp.o':obj/'src_libcamera_software_isp_software_isp.cpp.o.default.o'})
for f in (candidate,default):
 assert f.read_bytes().count(der.read_bytes())==1 and (can/'original-public.der').read_bytes() not in f.read_bytes()
archive=out/'libipa.a';kind,inputs,_=rule('src/ipa/libipa/libipa.a')
assert kind=='STATIC_LINKER'
files=[obj/('src_ipa_libipa_'+Path(t).name) for t in inputs];assert all(x.is_file() for x in files)
run(ndk/'llvm-ar','csrD',archive,*files)
ipa=out/'ipa_soft_simple.so';worker=out/'soft_ipa_proxy'
ipa_rep={'libipa.a':archive,'libcamera.so':candidate}|{x:obj/('src_ipa_simple_'+x) for x in ('ipa_context.cpp.o','soft_simple.cpp.o','algorithms_awb.cpp.o','algorithms_agc.cpp.o','algorithms_blc.cpp.o','algorithms_ccm.cpp.o','algorithms_lut.cpp.o')}
link('src/ipa/simple/ipa_soft_simple.so',ipa,ipa_rep)
link('src/libcamera/proxy/worker/soft_ipa_proxy',worker,{'libcamera.so':candidate,'meson-generated_.._soft_ipa_proxy_worker.cpp.o':obj/'src_libcamera_proxy_worker_soft_ipa_proxy_worker.cpp.o'})
for f in (candidate,default,ipa,worker):
 assert 'AArch64' in subprocess.check_output(['readelf','-h',f],text=True)
 assert 'BIND_NOW' in dyn(f) or 'NOW' in dyn(f)
 assert 'GNU_RELRO' in subprocess.check_output(['readelf','-l',f],text=True)
sign=out/'ipa_soft_simple.so.sign'
run(source/'src/ipa/ipa-sign.sh',key,ipa,sign)
run('openssl','dgst','-sha256','-verify',pub,'-signature',sign,ipa)
assert subprocess.run(['openssl','dgst','-sha256','-verify',str(pub),'-signature',str(old/'ipa_soft_simple.so.sign'),str(old/'ipa_soft_simple.so')],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL).returncode!=0
oldpub=out/'original-public.pem';run('openssl','pkey','-pubin','-inform','DER','-in',can/'original-public.der','-out',oldpub)
assert subprocess.run(['openssl','dgst','-sha256','-verify',str(oldpub),'-signature',str(sign),str(ipa)],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL).returncode!=0
receipt={'reference_r15':sha(ref),'core_checked':sha(candidate),'core_default':sha(default),'ipa_binary':sha(ipa),'worker':sha(worker),'libipa_static':sha(archive),
 'new_development_pubkey_der_sha256':sha(der),'IPA_signature_sha256':sha(sign),'IPA_signature_bytes':sign.stat().st_size,
 'immutable_R15_neon_object':sha(neon),'IPA_signature_proof':True,'old_key_rejected':True,'old_IPA_signature_rejected':True,'paired_link':True,'phone_qualification':False}
(out/'receipt.json').write_text(json.dumps(receipt,indent=2,sort_keys=True)+'\n')
print('Signed paired development link verified; no installation or phone qualification.')
