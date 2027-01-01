from pathlib import Path
import subprocess as sp,hashlib,json,argparse
p=Path(__file__).resolve().parent
ap=argparse.ArgumentParser();ap.add_argument('--deps',type=Path,required=True);ap.add_argument('--baseline-c2-source',type=Path,required=True);ap.add_argument('--ndk-toolchain',type=Path,required=True);ap.add_argument('--vendorlibs',type=Path,required=True);ap.add_argument('--systemlog',type=Path,required=True);ap.add_argument('--out',type=Path,required=True);a=ap.parse_args()
d=a.deps.resolve();b=a.baseline_c2_source.resolve();n=a.ndk_toolchain.resolve();r=a.out.resolve();r.mkdir(parents=True,exist_ok=True);u=b/'upstream'
c=d/'exact-clang/bin/clang-21';plat=d/'exact-clang/cxx/include/c++/v1'
version=sp.check_output([c,'--version'],text=True).splitlines()[0]
assert '14054843,' in version and '9f872551d3c681d06fd303b36f16ed5c274735eb' in version
incs=[p,u/'v4l2/include',u/'components/include',u/'common/include']+[d/i for i in 'minijail bufferpool c2hidl c2hal-common libhwbinder fmq fmq-base gtest c2base c2mapper foundation media-plugin libchrome generated libhidl-base libhidl-transport codec2-core codec2-vndk ui utils binder-utils math binder libcutils libsystem libhardware libbase liblog-inc libnativewindow nativebase arect gen-aidl/common/inc gen-aidl/graphics/inc binder-ndk-cpp binder-ndk-ndk binder-ndk-platform'.split()]
flags=[str(c),'--driver-mode=g++','--target=aarch64-linux-android35','--sysroot='+str(n/'sysroot'),'-resource-dir='+str(d/'exact-clang/resdir'),'-nostdinc++','-isystem',str(plat),'-isystem',str(d/'exact-clang/common-headers'),'-std=c++20','-DNDEBUG','-fPIC','-fno-exceptions','-fno-rtti','-O1','-Wall','-Werror','-Wno-unused-parameter','-Wno-sign-compare','-Wno-invalid-specialization','-Wno-inconsistent-missing-override','-Wno-deprecated-enum-enum-conversion','-Wno-deprecated-anon-enum-enum-conversion','-D__ANDROID_VNDK__','-DANDROID_API_LEVEL=37']+['-I'+str(i) for i in incs]
rows={}
for f in ('FlameEncoderBridge','FlameEncoderFactory','FlameEncoderEvidence','EncoderStoreIntegration'):
 o=r/(f+'.o')
 sp.run(flags+['-c',str(p/(f+'.cpp')),'-o',str(o)],check=True)
 assert o.read_bytes()[:20][16:20]==bytes([1,0,183,0])
 rows[o.name]=hashlib.sha256(o.read_bytes()).hexdigest()
# Actual store implementation from the proven baseline is compiled and linked
# for the integration symbol audit. R15 deployed service is not changed.
store=r/'BaselineComponentStore.o'
sp.run(flags+['-c',str(u/'components/ComponentStore.cpp'),'-o',str(store)],check=True)
assert store.read_bytes()[:20][16:20]==bytes([1,0,183,0])
rows[store.name]=hashlib.sha256(store.read_bytes()).hexdigest()
print(json.dumps({'compiler':version,'objects':rows,'compiled':True,'runtime':False,'registry':False},indent=2))
# Real shared library link with exact authorized pre-existing target vendor inputs.
pins=json.loads((b/'joint/TARGET-PINS.json').read_text())
v=a.vendorlibs.resolve()
libs=[v/x for x in sorted(pins['vendor_direct_link_inputs_sha256'])]
assert all(hashlib.sha256(x.read_bytes()).hexdigest()==pins['vendor_direct_link_inputs_sha256'][x.name] for x in libs)
lg=a.systemlog.resolve()
assert hashlib.sha256(lg.read_bytes()).hexdigest()==pins['system_liblog_link_input_sha256']
so=r/'libflame-venus-encoder-c2-qualification.so'
sp.run([str(n/'bin/aarch64-linux-android35-clang++'),'-nostdlib++','-shared','-Wl,-z,defs,--no-undefined,--as-needed,-z,relro,-z,now,-z,noexecstack,--allow-shlib-undefined','-o',str(so),*[str(r/x) for x in rows],*map(str,libs),str(lg),'-ldl','-lm','-lc'],check=True)
dyn=sp.check_output(['readelf','--wide','-d',str(so)],text=True)
assert 'BIND_NOW' in dyn and 'TEXTREL' not in dyn and 'RPATH' not in dyn and 'RUNPATH' not in dyn
syms=sp.check_output(['readelf','--wide','-Ws',str(so)],text=True)
assert 'createQualificationEncoderFactory' in syms and 'appendApprovedPublicEncoders' in syms and 'Component3run' in syms
print(json.dumps({'linked':True,'elf':so.name,'sha256':hashlib.sha256(so.read_bytes()).hexdigest(),'size':so.stat().st_size,'runtime':False,'registry':False},indent=2))
