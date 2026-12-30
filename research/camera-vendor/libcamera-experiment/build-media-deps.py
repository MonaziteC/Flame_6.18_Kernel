#!/usr/bin/env python3
"""Build AOSP android-17.0.0_r1 media libraries with Android NDK r28c.
Public source only. No device actions; libexif remains a separate shared library.
"""
import concurrent.futures,hashlib,json,os,re,shlex,shutil,subprocess,sys
from pathlib import Path
if len(sys.argv)!=6:raise SystemExit('usage: build-media-deps.py SOURCE_ROOT ANDROID_NDK_ROOT OUTPUT_NEW AOSP_LIBLOG_INCLUDE PLATFORM_LIBLOG_SO')
src=Path(sys.argv[1]).resolve();ndk=Path(sys.argv[2]).resolve();out=Path(sys.argv[3]).resolve();resume=os.environ.get('FLAME_FINALIZE_ONLY')=='1';out.mkdir(exist_ok=resume);loginc=Path(sys.argv[4]).resolve();logso=Path(sys.argv[5]).resolve();assert (loginc/'log/log.h').is_file() and logso.is_file()
bin=ndk/'toolchains/llvm/prebuilt/linux-x86_64/bin'
cc=str(bin/'aarch64-linux-android35-clang');cxx=cc+'++';ar=str(bin/'llvm-ar')
p=out/'prefix';inc=p/'include';lib=p/'lib';pc=lib/'pkgconfig'
inc.mkdir(parents=True,exist_ok=resume);pc.mkdir(parents=True,exist_ok=resume)
expected={'libjpeg-turbo':'6a656a99011af1bbbaf5929c8ee767117eab287a225e5406f91c2e439b5454ed',
          'libexif':'17999b51a13c9220bb5abde992c793c89ad32c88d1b0173607c879c4820dd7a4',
          'libyuv':'b8fefb078042f5c2a8ae82068fce51fbc206aa13d44946f7f470b14501ea9b48'}
def digest(f):return hashlib.file_digest(f.open('rb'),'sha256').hexdigest()
for k,h in expected.items():assert digest(src/(k+'.tgz'))==h
def lists(s,key='srcs'):
 return re.findall(r'\b'+key+r'\s*:\s*\[([^]]+)\]',s,flags=re.S)
def files(s):
 return re.findall(r'"([^"]+\.(?:c|cc|cpp|S))"',s)
jpeg=src/'libjpeg-turbo';exif=src/'libexif';yuv=src/'libyuv'
bp=(jpeg/'Android.bp').read_text();jbase=files(lists(bp)[0]);jarm=files(lists(bp[bp.index('arm64: {'):])[0])
assert len(jbase)==52 and len(jarm)==15
es=files(lists((exif/'Android.bp').read_text())[0]);ys=files(lists((yuv/'Android.bp').read_text())[0])
assert len(es)==12 and len(ys)==44
common=['-fPIC','-O2','-march=armv8-a','-D_FORTIFY_SOURCE=2','-fstack-protector-strong']
jobs=[]
for f in jbase+jarm:jobs.append(('jpeg',jpeg,f,cc,common+['-O3','-I'+str(jpeg),'-I'+str(jpeg/'simd/arm'),'-DWITH_SIMD','-DNO_GETENV','-DNEON_INTRINSICS','-Werror','-Wno-sign-compare','-Wno-unused-parameter']))
for f in es:jobs.append(('exif',exif,f,cc,common+['-I'+str(exif),'-I'+str(loginc),'-ftrapv','-Werror','-Wno-conversion','-Wno-unused-parameter','-Wno-missing-field-initializers','-Wno-switch','-Wno-absolute-value','-Wno-unused-value']))
for f in ys:
 extra=[]
 if f in ('source/compare_neon64.cc','source/row_neon64.cc'):
  # These official files contain explicit runtime-dispatched instructions.
  # Only enable assembler feature acceptance in those translation units;
  # disable autovectorization and audit advanced opcodes after build.
  extra=['-fno-vectorize','-fno-slp-vectorize','-Xclang','-target-feature','-Xclang','+dotprod','-Xclang','-target-feature','-Xclang','+i8mm']
 jobs.append(('yuv',yuv,f,cxx,common+extra+['-std=c++17' ,'-I'+str(yuv/'include'),'-I'+str(jpeg),'-Wall','-Werror','-Wno-unused-parameter','-fexceptions','-DHAVE_JPEG','-DLIBYUV_UNLIMITED_DATA','-DLIBYUV_DISABLE_SME','-DLIBYUV_DISABLE_SVE']))
for k in ('jpeg','exif','yuv'):(out/k).mkdir(exist_ok=resume)
def run(j):
 k,base,f,compiler,flags=j;assert (base/f).is_file(),f
 o=out/k/(f.replace('/','_')+'.o')
 c=[compiler]+flags+['-c',str(base/f),'-o',str(o)]
 if resume:
  assert o.is_file() and o.stat().st_size>0 and o.with_suffix('.log').is_file() and 'error:' not in o.with_suffix('.log').read_text(),o
  return k,o
 r=subprocess.run(c,capture_output=True,text=True)
 (o.with_suffix('.log')).write_text(r.stdout+r.stderr)
 if r.returncode:raise RuntimeError(f+'\n'+r.stdout+r.stderr)
 return k,o
results={k:[] for k in ('jpeg','exif','yuv')}
with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
 for k,o in pool.map(run,jobs):
  results[k].append(str(o))
  if len(results[k])%10==0:print(k,len(results[k]),flush=True)
for k,n in (('jpeg','libflame_jpeg.a'),('yuv','libflame_yuv.a')):
 subprocess.run([ar,'rcsD',str(lib/n)]+results[k],check=True)
# Shared, uniquely named EXIF library; never statically link the LGPL library.
subprocess.run([cc,'-shared','-Wl,--no-undefined,-z,relro,-z,now,-soname,libflame_exif.so','-o',str(lib/'libflame_exif.so')]+results['exif']+[str(logso),'-lm'],check=True)
# Include files from matching tagged source, not fabricated ABI.
for n in ('jconfig.h','jerror.h','jmorecfg.h','jpeglib.h'):shutil.copyfile(jpeg/n,inc/n)
shutil.copytree(exif/'libexif',inc/'libexif',ignore=shutil.ignore_patterns('*.c','Makefile*'))
shutil.copytree(yuv/'include'/'libyuv',inc/'libyuv');shutil.copyfile(yuv/'include/libyuv.h',inc/'libyuv.h')
for n,v,libs,req in [('libjpeg','2.1.5.1','-lflame_jpeg',''),('libexif','0.6.21','-lflame_exif',''),('libyuv','1916','-lflame_yuv','Requires.private: libjpeg\n')]:
 (pc/(n+'.pc')).write_text(f'prefix={p}\nlibdir=\u0024{{prefix}}/lib\nincludedir=\u0024{{prefix}}/include\nName: {n}\nDescription: Flame private AOSP Android17-r1 media dependency\nVersion: {v}\nLibs: -L\u0024{{libdir}} {libs}\nCflags: -I\u0024{{includedir}}\n{req}')
info={'source_tag':'android-17.0.0_r1','platform_liblog_link_input_sha256':digest(logso),'archive_digests':expected,'object_counts':{k:len(v) for k,v in results.items()},'libraries':{x.name:digest(x) for x in lib.iterdir() if x.is_file()},'arch':'Android API35 arm64-v8a, baseline armv8-a; assembler options only on runtime-dispatched compare_neon64/row_neon64, no autovectorization there; SVE/SME disabled; NEON JPEG'}
(out/'BUILD.json').write_text(json.dumps(info,indent=2)+'\n');print(json.dumps(info,indent=2),flush=True)
