#!/usr/bin/env python3
"""R15 exact-output SIMD rebuild from actual R13 canonical AGC link closure.
No HAL/IPA/metadata/RAW/firmware changes or device I/O.
"""
import argparse,hashlib,json,re,shlex,subprocess,shutil
from pathlib import Path
from mesonbuild.scripts.depfixer import fix_rpath
p=argparse.ArgumentParser(description=__doc__)
for n in ('build','source','canonical','retained','ndk-bin','ninja','out'):p.add_argument('--'+n,type=Path,required=True)
a=p.parse_args()
b=a.build.resolve();s=a.source.resolve();can=a.canonical.resolve();old=a.retained.resolve();ndk=a.ndk_bin.resolve();out=a.out.resolve();here=Path(__file__).resolve().parent
assert not out.exists();out.mkdir(parents=True)
sha=lambda f:hashlib.sha256(Path(f).read_bytes()).hexdigest()
def ck(f,h):assert sha(f)==h,(f,sha(f))
def run(*args,**kw):return subprocess.run([str(x) for x in args],check=True,**kw)
old_pin='745898efb71a28d61a1c55fc154e527bee2d02253f411d5c99c58bbe23e6be44'
ck(can/'libcamera.so',old_pin)
pins={'delayed_controls.cpp.o':'69d7ab851f9db999036f79675681af0af2f08faa8699de10e4403700fbdd2dd1',
      'v4l2_device.cpp.o':'327b15a8b84b77c2a3d474e6fa0886c8c93a9356d415b7324c8aaa72ca3d4fa4',
      'pipeline_simple_simple.cpp.o':'317cb1e27f6a1206fad6087b5750b2a3eadb6e995a7ca52004e1a85931fa583c',
      'libyaml.a':'e56c444ccdf33ef8e9d0c9da39b71b247287fe8262b4aac979faa9a073c0cfd7'}
paths={'delayed_controls.cpp.o':can/'obj/delayed_controls.cpp.o','v4l2_device.cpp.o':can/'obj/v4l2_device.cpp.o',
       'pipeline_simple_simple.cpp.o':can/'obj/simple.cpp.o','libyaml.a':can/'yaml-obj/libyaml.a'}
for n,f in paths.items():ck(f,pins[n])
deps={'libcamera-base.so':'db0dc3c0e01431a284ca9d7391bf16df654e0162b7838582a378af563c0df29d',
      'libcrypto.so':'ba2c136138784fbd59f5f3e8eae3a2af510ff3777ff4fb43c1b4bf92ccf5b73e',
      'libc++_shared.so':'f9992c4ba6b7c5a716e3a202fceb1ce029d6a2b0605838ac6b3219f489dd7970',
      'camera.msmnile.so':'f2b6f7dca9b45b0bf0ac0b51882dd4c8854e10db364876f8a4b749e7d8a4766d',
      'ipa_soft_simple.so':'5fa51c1a734ce33f13204b299e4a19893c6187f3b62c4cac0c6538b6b4b2ab5e',
      'ipa_soft_simple.so.sign':'0e1e9fc495b38e837cfa345e05e94fe8c23d361907dd11708d02740a7c839214'}
for n,h in deps.items():ck(old/n,h)
link=shlex.split(subprocess.check_output([str(a.ninja.resolve()),'-t','commands','src/libcamera/libcamera.so'],cwd=b,text=True).splitlines()[-1])
used=set()
for i,t in enumerate(link):
 n=Path(t).name
 if n in paths:link[i]=str(paths[n]);used.add(n)
 if n in ('libcamera-base.so','libcrypto.so'):link[i]=str(old/n)
 if t.startswith('-Wl,-rpath,'):link[i]='-Wl,-rpath,$ORIGIN/base:/vendor/lib64:/'
assert used==set(paths)
def release(cmd,dest):
 cmd=cmd[:];cmd[cmd.index('-o')+1]=str(dest)
 run(*cmd,cwd=b)
 def entries():return re.findall(r'\((?:RUNPATH|RPATH)\).*?\[([^\]]*)\]',subprocess.check_output(['readelf','-d',str(dest)],text=True))
 if entries():fix_rpath(str(dest),{e.encode() for r in entries() for e in r.split(':')},'','',{},False)
 assert not entries()
 run(ndk/'llvm-strip','--strip-unneeded',dest)
 print(dest.name,sha(dest),dest.stat().st_size)
 return sha(dest)
assert release(link,out/'reference-relinked.so')==old_pin
assert (out/'reference-relinked.so').read_bytes()==(can/'libcamera.so').read_bytes()
rel='src/libcamera/software_isp/flame_bgr_nv12.cpp'
inc='src/libcamera/software_isp/flame_bgr_nv12.h'
basepart=out/'edit'
for name in (rel,inc):
 (basepart/name).parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(s/name,basepart/name)
ck(here/'neon-nv12.patch','17129ef26f5ccb3460f6593baa6172b6a60b3904c2816329da716198d32f2ec8')
run('git','apply','--check',here/'neon-nv12.patch',cwd=basepart);run('git','apply',here/'neon-nv12.patch',cwd=basepart)
db=json.loads((b/'compile_commands.json').read_text());matches=[r for r in db if r['file'].endswith('/'+rel)];assert len(matches)==1
rec=matches[0];cmd=shlex.split(rec['command']);obj=out/'flame_bgr_nv12.o'
for k in ('-o','-MQ'):cmd[cmd.index(k)+1]=str(obj)
cmd[cmd.index('-MF')+1]=str(out/'flame_bgr_nv12.d')
cmd[cmd.index('-c')+1]=str(basepart/rel)
cmd[1:1]=['-ffile-prefix-map='+str(basepart)+'=../src/libcamera-r15-neon']
run(*cmd,cwd=rec['directory'])
objbase='software_isp_flame_bgr_nv12.cpp.o'
j=[i for i,t in enumerate(link) if Path(t).name==objbase];assert len(j)==1
baseobj=(b/link[j[0]]).resolve();assert baseobj.is_file()
link[j[0]]=str(obj);new=out/'libcamera.so';newsha=release(link,new)
# Exact dynamic symbols including ordered NEEDED, data/TLS ABI and byte-identical original verification key.
def reout(*c):return subprocess.check_output(['readelf','--wide',*map(str,c)],text=True)
def syms(f):
 r={}
 for l in reout('--dyn-syms',f).splitlines():
  v=l.split()
  if len(v)>=8 and v[0].endswith(':') and v[0][:-1].isdigit():
   x=(v[3],v[4],v[5],v[6]=='UND',int(v[2]) if v[3] in ('OBJECT','TLS') else 0)
   assert v[7] not in r or r[v[7]]==x;r[v[7]]=x
 return r
m,n=syms(can/'libcamera.so'),syms(new);assert m==n
needed=lambda f:re.findall(r'\(NEEDED\).*?\[([^\]]*)\]',reout('-d',f))
assert needed(new)==needed(can/'libcamera.so')==['libcamera-base.so','libcrypto.so','libc++_shared.so','libdl.so','libc.so']
header=reout('-h',new);dyn=reout('-d',new);segments=reout('-l',new)
assert 'AArch64' in header and 'DYN (Shared object file)' in header and 'GNU_RELRO' in segments
assert any('GNU_STACK' in x and 'RW ' in x and 'RWE' not in x for x in segments.splitlines())
assert 'BIND_NOW' in dyn or 'NOW' in dyn
assert '/workspace/' not in new.read_bytes().decode('latin1') and '/tmp/' not in new.read_bytes().decode('latin1')
der=can/'original-public.der';ck(der,'2d8fa66c3c4bd95be0d2b34e729b11e8ae16f41de2fe67bd368e23e0e1be0ff6')
assert new.read_bytes().count(der.read_bytes())==1
run('openssl','pkey','-pubin','-inform','DER','-in',der,'-out',out/'original-public.pem')
run('openssl','dgst','-sha256','-verify',out/'original-public.pem','-signature',old/'ipa_soft_simple.so.sign',old/'ipa_soft_simple.so')
# Fixture linkage uses actual original and newly compiled NDK objects. Rename a
# test-only copy of old reference object solely to call both in one executable.
oldnm=reout('-s',baseobj);v=re.search(r'FUNC\s+GLOBAL\s+DEFAULT\s+\d+\s+(\S*bgr24ToNv12\S*)',oldnm);assert v
refobj=out/'test-reference-only.o';fix=out/'fixture.elf';run(ndk/'llvm-objcopy','--redefine-sym',v.group(1)+'=old_bgr24',baseobj,refobj)
run(ndk/'aarch64-linux-android35-clang++','-std=c++17','-O3','-Wall','-Werror','-ffreestanding','-fno-builtin','-fno-exceptions','-fno-rtti','-fno-stack-protector','-nostdlib','-static','-Wl,-e,_start','-I'+str((basepart/inc).parent),here/'neon-fixture.cpp',refobj,obj,'-o',fix)
run('python3',here/'run-aarch64-fixture.py',fix)
receipt={'camera_baseline_sha256':old_pin,'camera_candidate_sha256':newsha,'bytes':new.stat().st_size,'source_patch_sha256':sha(here/'neon-nv12.patch'),'old_object_sha256':sha(baseobj),'new_object_sha256':sha(obj),'all_dyn_symbols_match_R13':True,'dynamic_symbols':len(m),'original_signed_IPA_unchanged':True,'NEEDED':needed(new),'halo_raw_hdr_metadata_change':False,'hardware_codec_change':False,'phone_qualified':False,'ARM64_synthetic_fixture_pass':True,'linked_fixture_sha256':sha(fix)}
(out/'receipt.json').write_text(json.dumps(receipt,indent=2,sort_keys=True)+'\n')
print(json.dumps(receipt,indent=2))
