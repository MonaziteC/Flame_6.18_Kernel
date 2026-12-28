#!/usr/bin/env python3
"""Reproduce the actually linked Flame QPR2 HWC with authorized target DSOs."""
import argparse,pathlib,re,shlex,subprocess,concurrent.futures,hashlib
P=pathlib.Path;ap=argparse.ArgumentParser(description=__doc__)
for n in ('source','aospless','r2-deps','platform-headers','aidl-generated','kernel-headers',
          'clang','clang-resource','ndk','vendor-libs','system-reference','out'):
 ap.add_argument('--'+n,required=True,type=P)
ap.add_argument('--jobs',type=int,default=5)
a=ap.parse_args()
src=a.source.resolve();pkg=a.aospless.resolve();deps=a.r2_deps.resolve();platform=a.platform_headers.resolve()
gen=a.aidl_generated.resolve();uapi=a.kernel_headers.resolve();v=a.vendor_libs.resolve();s=a.system_reference.resolve()
ndk=a.ndk.resolve();cc=str(a.clang.resolve());out=a.out.resolve()
out.mkdir(parents=True,exist_ok=False);objs=out/'objects';objs.mkdir()
def run(cmd,**k):subprocess.run(list(map(str,cmd)),check=True,**k)
def needed(p):
 raw=subprocess.check_output(['readelf','-d',str(p)],text=True)
 return re.findall(r'\[([^]]+)\]', '\n'.join(l for l in raw.splitlines() if '(NEEDED)' in l))
old=v/'android.hardware.composer.hwc3-service.drm'
assert hashlib.sha256(old.read_bytes()).hexdigest()=='fa84075c507c1561169395862a8857d2324236012e5330fab4397384ee7720cb'
assert b'07c2ff93a65553c0f274ab0f688fd55f42402fac' in (v/'android.hardware.graphics.composer3-V5-ndk.so').read_bytes()
assert 'FLAME_AOD_REQUEST_V1' in (src/'drm/FlameAod.cpp').read_text()
flags=shlex.split((pkg/'toolchain_wrapper/sharedlib.cppflags').read_text().replace('[BASE_DIR]',str(pkg)))
flags=[f for f in flags if not f.startswith('-mcpu=') and '-ndk-source/gen/include' not in f
       and 'clang-r522817/' not in f and 'bionic/libc/' not in f and f!='-nostdlibinc'
       and not any('/frameworks/native/libs/'+d+'/include' in f for d in ['math','ui','nativebase','nativewindow'])
       and f not in ['-g','-gz=zstd','-gsimple-template-names','-D__ANDROID_VENDOR_API__=202404']]
flags=[('aarch64-linux-android37' if f=='aarch64-linux-android10000' else f) for f in flags]
flags[:0]=['-I'+str(gen/n/'include') for n in ['common-V2','graphics-common-V7','drm-common-V1','composer3-V5']]
flags[:0]=['-I'+str(platform/n) for n in ['binder-cpp','binder-platform','binder-ndk']]
flags[:0]=['-I'+str(uapi),'-I'+str(uapi/'drm')]
flags[:0]=['-I'+str(deps/'composer-utils'),'-I'+str(deps/'common-support/include'),'-isystem'+str(deps/'libdisplay-info/include')]
flags[:0]=['-isystem'+str(deps/n) for n in ['math','ui','ui-private','ui-types','ui-vndk','arect','nativebase','nativewindow','lz4']]
flags[:0]=['--sysroot='+str(ndk/'sysroot'),'-nostdinc++','-isystem'+str(platform/'libcxx-platform-config'),'-isystem'+str(platform/'libcxx-r584948')]
flags+=['-resource-dir='+str(a.clang_resource.resolve()),'-I'+str(src),'-std=gnu++20','-Wall','-Wextra','-Werror',
        '-Wno-missing-designated-field-initializers','-Wno-unused-parameter','-D_LIBCPP_ENABLE_THREAD_SAFETY_ANNOTATIONS',
        '-DHWC2_USE_CPP11','-DHWC2_INCLUDE_STRINGIFICATION','-fno-rtti','-DLOG_TAG="drmhwc"','-DHAS_LIBDISPLAY_INFO',
        '-DHAS_LZ4','-DUSE_IMAPPER4_METADATA_API','-fPIC','-fno-exceptions','-ffunction-sections','-fdata-sections',
        '-fstack-protector-strong','-ftrivial-auto-var-init=zero','-g0','-fvisibility-inlines-hidden',
        '-Wno-error=deprecated-declarations','-D__ANDROID_VENDOR_API__=202604']
bp=(src/'Android.bp').read_text();files=[]
for n in ['drm_hwcomposer_common','drm_hwcomposer_hwc3','drm_hwcomposer_service']:
 b=re.search(r'filegroup\s*\{\s*name:\s*"'+n+r'"\s*,(.*?)\n\}',bp,re.S).group(1)
 files.extend(re.findall(r'"([^"]+\.cpp)"',b))
files+=['bufferinfo/legacy/BufferInfoLibdrm.cpp']
assert len(files)==len(set(files))==60
def compile_cpp(rel):
 obj=objs/(rel.replace('/','_')+'.o')
 run([cc,'--driver-mode=g++',*flags,'-c',src/rel,'-o',obj],cwd=src)
 return obj
with concurrent.futures.ThreadPoolExecutor(max_workers=a.jobs) as pool:
 all_objs=list(pool.map(compile_cpp,files))
native=objs/'libaidlcommonsupport_NativeHandle.cpp.o'
run([cc,'--driver-mode=g++',*flags,'-Wno-sign-compare','-c',deps/'common-support/NativeHandle.cpp','-o',native])
all_objs.append(native)
di=deps/'libdisplay-info';table=out/'pnp-id-table.c';empty=out/'pnp.ids';empty.write_text('')
run(['python3',di/'tool/gen-search-table.py',empty,table,'pnp_id_table'])
c_files=['cta.c','cta-vic.c','cta-vic-table.c','cvt.c','displayid.c','displayid2.c','dmt.c','dmt-table.c','edid.c','gtf.c','hdmi-vic.c','info.c','log.c','memory-stream.c']
c_objs=[]
for f in [di/n for n in c_files]+[table]:
 obj=objs/('di-'+f.stem+'.o')
 run([cc,'--target=aarch64-linux-android37','--sysroot='+str(ndk/'sysroot'),
      '-resource-dir='+str(a.clang_resource.resolve()),'-std=c11','-fPIC','-O2','-D_ANDROID','-I'+str(di/'include'),'-I'+str(di),'-c',f,'-o',obj],cwd=di)
 c_objs.append(obj)
archive=out/'libdisplay_info-r2.a';run([ndk/'bin/llvm-ar','rcs',archive,*sorted(c_objs)])
libs=['-Wl,--no-as-needed',v/'drm_hwcomposer_atom_reporter.so',v/'libcutils.so',v/'libdrm.so',
      v/'libhardware.so',v/'libhidlbase.so',v/'liblz4.so',pkg/'objs/libsync.vendor.so',v/'libui.so',
      v/'android.hardware.graphics.composer3-V5-ndk.so',v/'libbase.so',s/'libbinder_ndk.so',s/'liblog.so',
      v/'libutils.so',v/'libc++.so','-lc','-lm','-ldl','-Wl,--as-needed',
      v/'android.hardware.common-V2-ndk.so',v/'android.hardware.graphics.common-V7-ndk.so',v/'android.hardware.drm.common-V1-ndk.so']
elf=out/'android.hardware.composer.hwc3-service.drm'
run([ndk/'bin/aarch64-linux-android35-clang++','-nostdlib++','-pie',
     '-Wl,-z,relro,-z,now,-z,noexecstack,--no-undefined,--allow-shlib-undefined,--gc-sections,--as-needed,--build-id=sha1',
     '-o',elf,*sorted(all_objs),archive,*libs])
run([ndk/'bin/llvm-strip','--strip-unneeded',elf])
assert needed(elf)==needed(old),'Unexpected direct dependency ABI change'
print('ARM64 HWC 60 production sources + NativeHandle + 15 display-info objects built, linked.')
print('Exact target-library NEEDED list:',needed(elf))
print('SHA256:',hashlib.sha256(elf.read_bytes()).hexdigest(),elf)
