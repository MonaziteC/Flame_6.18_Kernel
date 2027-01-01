#!/usr/bin/env python3
"""Build pinned R11 source closure with historical diagnostic paths for exact comparison.
No device/vendor writes. Do not copy temporary build-key or generated vendor ELF into a public repo.
"""
import argparse,hashlib,os,re,shutil,string,subprocess,tarfile
from pathlib import Path
p=argparse.ArgumentParser(description=__doc__)
for name in ('repo','work','libcamera-tar','yaml-tar','boring-tar','retained','ndk-bin','ninja','meson'):
 p.add_argument('--'+name,type=Path,required=True)
p.add_argument('--jobs',type=int,default=4)
a=p.parse_args()
w=a.work.resolve();repo=a.repo.resolve();old=a.retained.resolve();ndk=a.ndk_bin.resolve()
assert not w.exists(),w
w.mkdir(parents=True)
def run(cmd,**kw):subprocess.run([str(x) for x in cmd],check=True,**kw)
def sha(f):return hashlib.sha256(Path(f).read_bytes()).hexdigest()
def matches(f,h):assert sha(f)==h,(Path(f).name,sha(f))
matches(a.libcamera_tar,'cab2196b55487cfc27a1cbf0f83eb420194d280bb44cc6c88a1311ff154844d1')
matches(a.yaml_tar,'fa240dbf262be053f3898006d502d514936c818e422afdcf33921c63bed9bf2e')
matches(old/'libcamera.so','78a3875103361d03bf6ae0d3d89846a609d350c7d658703f17b2148ce14392b0')
matches(old/'libcamera-base.so','db0dc3c0e01431a284ca9d7391bf16df654e0162b7838582a378af563c0df29d')
matches(old/'libcrypto.so','ba2c136138784fbd59f5f3e8eae3a2af510ff3777ff4fb43c1b4bf92ccf5b73e')
matches(old/'ipa_soft_simple.so','5fa51c1a734ce33f13204b299e4a19893c6187f3b62c4cac0c6538b6b4b2ab5e')
matches(old/'ipa_soft_simple.so.sign','0e1e9fc495b38e837cfa345e05e94fe8c23d361907dd11708d02740a7c839214')
def extract(tgz,d):
 d.mkdir(parents=True,exist_ok=True)
 with tarfile.open(tgz) as t:t.extractall(d,filter='data')
extract(a.libcamera_tar,w/'src')
src=w/'src/libcamera-r9';(w/'src/libcamera-0.5.2').rename(src)
extract(a.yaml_tar,w/'deps-src');ys=w/'deps-src/yaml';(w/'deps-src/libyaml-0.2.5').rename(ys)
bs=w/'deps-src/boring';extract(a.boring_tar,bs)
# Gitiles gzip envelope can change; verify complete pinned tree content/modes.
def gitobj(typ,d):return hashlib.sha1(typ+b' '+str(len(d)).encode()+b'\0'+d).digest()
def tree(d):
 acc=[]
 for x in d.iterdir():
  n=os.fsencode(x.name)
  if x.is_symlink():
   m=b'120000';v=gitobj(b'blob',os.fsencode(os.readlink(x)));k=n
  elif x.is_dir():m=b'40000';v=tree(x);k=n+b'/'
  else:
   m=b'100755' if x.stat().st_mode&0o111 else b'100644'
   v=gitobj(b'blob',x.read_bytes());k=n
  acc.append((k,m+b' '+n+b'\0'+v))
 return gitobj(b'tree',b''.join(x for k,x in sorted(acc)))
assert tree(bs).hex()=='ea5fd26028dc964e2a13578d51a7e65818352d53','BoringSSL immutable tree mismatch'
cv=repo/'research/camera-vendor/libcamera-experiment';fs=repo/'research/flame-audio/r23-f25';fh=repo/'research/flame-camera/f25-raw-hal'
series=[
(cv/'0001-libcamera-v0.5.2-imx363-properties.patch','ba4252dc80ae2b0597e87890bd736bf9ea568b12ddbe7c71c22e43350689aa27'),
(cv/'0002-libcamera-v0.5.2-bionic-thread-affinity.patch','f79d97f0e41849f0c2d5665d70f27c162baa62fdaeafc921423151551785995b'),
(cv/'0003-libcamera-v0.5.2-softisp-nv12-experimental.patch','f6549b81fc8d8e93672bd809d88e31443292c8e00b29b72609f0a65e26987dc8'),
(repo/'research/camera-vendor/libcamera-integrity-followup/0004-libcamera-v0.5.2-softisp-frame-integrity.patch','604e1be8cdfb2814bf32c62ba140afbc0b7ce0a8fff34bdf973cc0148939df1a'),
(cv/'0005-libcamera-v0.5.2-flame-camera3-experimental.patch','fc908f1d2bc78bd48dc09b550a500c124fcc5ea5ea29c65cf2e213889478fedb'),
(fs/'camera-ssc-r2/camera/0006-libcamera-v0.5.2-flame-imx363-cfa.patch','7b73f827a22a4bd94400bae3cad568dd5d58db0b26bd661116da7b91c4ca4229'),
(fs/'camera-ssc-r6/camera/0007-flame-two-row-nv12.patch','f0e7e7c6772f471d90be4ac1fbe1f0dfeb8338b8c97efc522b7c7bcd2b7f2509'),
(fh/'raw-core.patch','bcf10b125cc4c8f6c09968249f75bf6c98ae9b57d89fea7d0622c28f6e312f5c'),
(fh/'raw-sensor-properties.patch','75379689300b78831178a2df04f329b7ef4aa33fb2a42a504045a91e63ca2e6c')]
for file,d in series:
 matches(file,d);run(['git','apply','--check',file],cwd=src);run(['git','apply',file],cwd=src)
oldbytes=(old/'libcamera.so').read_bytes()
# Recover legacy __FILE__ prefix only from actual hash-pinned input.
# This legacy diagnostic metadata must be reproduced for baseline equality,
# but is not retained in the subsequent canonical candidate.
pr=re.findall(br'(/[^\x00\r\n ]+/deps-src/yaml)/src/reader\.c\x00',oldbytes)
assert len(pr)==1,'cannot recover original libyaml diagnostic prefix'
prefix=pr[0].decode()
P=w/'prefix';(P/'lib/pkgconfig').mkdir(parents=True);(P/'include').mkdir()
objs=w/'yobj';objs.mkdir()
for n in 'api dumper emitter loader parser reader scanner writer'.split():
 run([ndk/'aarch64-linux-android35-clang','-O2','-fPIC','-I'+str(ys/'include'),
      '-ffile-prefix-map='+str(ys)+'='+prefix,
      '-DYAML_VERSION_MAJOR=0','-DYAML_VERSION_MINOR=2','-DYAML_VERSION_PATCH=5',
      '-DYAML_VERSION_STRING="0.2.5"','-c',ys/'src'/(n+'.c'),'-o',objs/(n+'.o')])
run([ndk/'llvm-ar','rcs',P/'lib/libyaml.a',*sorted(objs.glob('*.o'))])
shutil.copyfile(ys/'include/yaml.h',P/'include/yaml.h')
(P/'lib/pkgconfig/yaml-0.1.pc').write_text(f'Name: yaml\nDescription: upstream libyaml\nVersion: 0.2.5\nCflags: -I{P}/include\nLibs: {P}/lib/libyaml.a\n')
(P/'lib/pkgconfig/libcrypto.pc').write_text(f'Name: libcrypto\nDescription: retained Android ARM64 BoringSSL\nVersion: 1\nCflags: -I{bs}\nLibs: {old}/libcrypto.so\n')
cross=w/'ndk.ini'
pkg=shutil.which('pkg-config');assert pkg
cross.write_text(f"""[binaries]
c = '{ndk}/aarch64-linux-android35-clang'
cpp = '{ndk}/aarch64-linux-android35-clang++'
ar = '{ndk}/llvm-ar'
strip = '{ndk}/llvm-strip'
pkg-config = '{pkg}'
[host_machine]
system = 'android'
cpu_family = 'aarch64'
cpu = 'armv8-a'
endian = 'little'
[properties]
pkg_config_libdir = '{P}/lib/pkgconfig'
""")
b=w/'android'
env={**os.environ,'PATH':str(a.ninja.resolve().parent)+os.pathsep+os.environ['PATH']}
run([a.meson.resolve(),'setup',b,src,'--cross-file',cross,'--prefix=/vendor','--libdir=lib64','--buildtype','release','--wrap-mode=nofallback',
 '-Dandroid=disabled','-Dandroid_platform=flame','-Dpipelines=simple','-Dipas=simple','-Dudev=disabled','-Dcam=disabled','-Ddocumentation=disabled','-Dgstreamer=disabled','-Dlc-compliance=disabled','-Dpycamera=disabled','-Dqcam=disabled','-Dtest=false','-Dtracing=disabled','-Dv4l2=disabled'],env=env)
config=(b/'config.h').read_text().splitlines()
for flag in ('FLAME_CAMERA_ANDROID','HAVE_IPA_PUBKEY','HAVE_CRYPTO'):assert f'#define {flag} 1' in config
# Upstream Meson may generate a disposable private key as a build dependency.
# It stays only in this local isolated build; we overwrite generated PUBLIC cpp
# with exact original DER. No signature generated/modified, no IPA built.
run([a.ninja.resolve(),'-C',b,'src/libcamera/ipa_pub_key.cpp'],env=env)
kp=bytes.fromhex('30820122300d06092a864886f70d01010105000382010f00')
kh='2d8fa66c3c4bd95be0d2b34e729b11e8ae16f41de2fe67bd368e23e0e1be0ff6'
keys=[oldbytes[m.start():m.start()+294] for m in re.finditer(re.escape(kp),oldbytes)]
keys=[k for k in keys if hashlib.sha256(k).hexdigest()==kh];assert len(keys)==1
key=keys[0]
(b/'src/libcamera/ipa_pub_key.cpp').write_text(string.Template((src/'src/libcamera/ipa_pub_key.cpp.in').read_text()).substitute(ipa_key=', '.join('0x%02x'%v for v in key)))
(w/'original-public.der').write_bytes(key)
run(['openssl','pkey','-pubin','-inform','DER','-in',w/'original-public.der','-out',w/'original-public.pem'])
run(['openssl','dgst','-sha256','-verify',w/'original-public.pem','-signature',old/'ipa_soft_simple.so.sign',old/'ipa_soft_simple.so'])
run([a.ninja.resolve(),'-j',str(a.jobs),'-C',b,'src/libcamera/libcamera.so'],env=env)
# No installation. rebuild-canonical.py checks old byte equality directly.
print('PASS source closure prepared. Run rebuild-canonical.py twice to enforce exact old and final candidate pins.')
