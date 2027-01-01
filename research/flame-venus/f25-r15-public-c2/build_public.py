#!/usr/bin/env python3
"""AArch64 source candidate compile/link only. No device install, no fake DSOs."""
from pathlib import Path
import argparse, concurrent.futures, hashlib, json, re, subprocess as sp
P=Path(__file__).resolve().parent

def sha(x):return hashlib.sha256(x.read_bytes()).hexdigest()
p=argparse.ArgumentParser();p.add_argument('base',type=Path);p.add_argument('deps',type=Path);p.add_argument('ndk',type=Path);p.add_argument('archives',type=Path);p.add_argument('vendorlibs',type=Path);p.add_argument('systemlog',type=Path);p.add_argument('out',type=Path);p.add_argument('--jobs',type=int,default=3);p.add_argument('--evidence-lock',type=Path);a=p.parse_args();b,d,n,ar,v,lg,out=(x.resolve() for x in [a.base,a.deps,a.ndk,a.archives,a.vendorlibs,a.systemlog,a.out]);out.mkdir(exist_ok=False)
c=d/'exact-clang/bin/clang-21';version=sp.check_output([c,'--version'],text=True).splitlines()[0];assert '14054843,' in version and '9f872551d3c681d06fd303b36f16ed5c274735eb' in version
plat=d/'exact-clang/cxx/include/c++/v1';assert re.search(r'^#define _LIBCPP_ABI_NAMESPACE __1$',(plat/'__config_site').read_text(),re.M)
u=b/'upstream';j=b/'joint';g=P/'generated'
incs=[P,P/'include',j/'decoder/v4l2/include',j/'decoder/common/include',u/'v4l2/include',u/'components/include',u/'common/include']+[d/i for i in 'minijail bufferpool c2hidl c2hal-common libhwbinder fmq fmq-base gtest c2base c2mapper foundation media-plugin libchrome generated libhidl-base libhidl-transport codec2-core codec2-vndk ui utils binder-utils math binder libcutils libsystem libhardware libbase liblog-inc libnativewindow nativebase arect gen-aidl/common/inc gen-aidl/graphics/inc binder-ndk-cpp binder-ndk-ndk binder-ndk-platform'.split()]
for inc in incs:assert inc.is_dir(),inc
flags=[str(c),'--driver-mode=g++','--target=aarch64-linux-android35','--sysroot='+str(n/'sysroot'),'-resource-dir='+str(d/'exact-clang/resdir'),'-nostdinc++','-isystem',str(plat),'-isystem',str(d/'exact-clang/common-headers'),'-std=c++20','-DNDEBUG','-fPIC','-fno-exceptions','-fno-rtti','-O1','-Wall','-Werror','-Wno-unused-parameter','-Wno-sign-compare','-Wno-invalid-specialization','-Wno-inconsistent-missing-override','-Wno-deprecated-enum-enum-conversion','-Wno-deprecated-anon-enum-enum-conversion','-D__ANDROID_VNDK__','-DANDROID_API_LEVEL=37']+['-I'+str(i) for i in incs]
lock=a.evidence_lock.resolve() if a.evidence_lock else P/'PublicEvidenceLock.cpp';assert lock.is_file() and lock.name=='PublicEvidenceLock.cpp'
files=[P/f for f in ('PublicService.cpp','PublicCapabilities.cpp','FlameVenusVerified-public.cpp','boot_guard.cpp','observe_boot.cpp')]+[lock]+list(g.glob('*.cpp'))
for f in 'v4l2/V4L2ComponentCommon v4l2/V4L2DecodeComponent v4l2/V4L2DevicePoller components/VideoDecoder components/VideoFramePool components/ComponentStore components/DecodeComponent common/Common common/Fourcc common/H264 common/H264NalParser common/HEVCNalParser common/NalParser common/VideoPixelFormat common/VideoTypes components/VideoFrame'.split():
 files.append(next(k/(f+'.cpp') for k in [j/'decoder',u] if (k/(f+'.cpp')).is_file()))
def compile(x):
 dst=out/(x.stem+'.o');sp.run(flags+[f'-ffile-prefix-map={P}=/flame-public-c2',f'-ffile-prefix-map={b}=/flame-proven-r13',f'-ffile-prefix-map={d}=/flame-deps','-c',str(x),'-o',str(dst)],check=True)
 h=dst.read_bytes()[:20];assert h[:6]==b'\x7fELF\x02\x01' and h[16:20]==bytes([1,0,183,0]);return dst.name,sha(dst)
with concurrent.futures.ThreadPoolExecutor(a.jobs) as e:objs=dict(e.map(compile,files))
print('Compiled',len(objs),'real AArch64 TUs',flush=True)
ars=[ar/x for x in ('libflame-chrome-source.a','libflame-event-source.a','libflame-b64-source.a')];expected=('1cd7fd97e5f4c6199070a383befbdd26e390bb45ddc6173bba41a49e1f1b65e1','000673e09dd34eaf931356aadc330ec07d643d5596379e8a30953965d3de0396','3458f79ff443c043367370ee547bd287dd69c5fe21497d7642a783cef033a04e');assert tuple(map(sha,ars))==expected
pins=json.loads((j/'TARGET-PINS.json').read_text());libs=[v/x for x in sorted(pins['vendor_direct_link_inputs_sha256'])];assert all(sha(x)==pins['vendor_direct_link_inputs_sha256'][x.name] for x in libs);assert sha(lg)==pins['system_liblog_link_input_sha256']
ld=n/'bin/aarch64-linux-android35-clang++';hard=['-nostdlib++','-pie','-Wl,-z,defs,--no-undefined,--as-needed,-z,relro,-z,now,-z,noexecstack,--allow-shlib-undefined,--gc-sections,--exclude-libs,ALL']
outputs={}
for name,sel in [('android.hardware.media.c2-default-service',[out/k for k in objs if k not in ('boot_guard.o','observe_boot.o')]),('flame_venus_boot_guard',[out/'boot_guard.o',out/'PublicEvidenceLock.o']),('flame_venus_observe_boot',[out/'observe_boot.o'])]:
 dst=out/name;sp.run([ld,*hard,'-o',dst,*sel,'-Wl,--start-group',*(ars if name.startswith('android.hardware') else []),'-Wl,--end-group',*libs,lg,'-ldl','-lm','-lc'],check=True)
 dyn=sp.check_output(['readelf','-Wd',dst],text=True);ph=sp.check_output(['readelf','-Wl',dst],text=True);assert not re.search(r'RPATH|RUNPATH|TEXTREL',dyn) and 'BIND_NOW' in dyn and 'GNU_RELRO' in ph and 'Requesting program interpreter: /system/bin/linker64' in ph and re.search(r'GNU_STACK.* RW ',ph)
 outputs[name]={'sha256':sha(dst),'size':dst.stat().st_size,'needed':re.findall(r'\(NEEDED\).*\[(.*)\]',dyn)}
print(json.dumps(outputs,indent=2),flush=True);(out/'build-receipt.json').write_text(json.dumps({'compiler':version,'objects':objs,'outputs':outputs,'registration_tested':False,'runtime_tested':False,'default_enabled':False,'qualification_traits_authorized':bool(a.evidence_lock),'evidence_lock_sha256':sha(lock)},indent=2)+'\n')
