#!/usr/bin/env python3
"""Compile every real local probe object; never substitute mocks or auto-enable a service."""
from pathlib import Path
import argparse, concurrent.futures, hashlib, json, re, subprocess as sp
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
 ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('source',type=Path);ap.add_argument('deps',type=Path);ap.add_argument('ndk_llvm',type=Path);ap.add_argument('out',type=Path);ap.add_argument('--jobs',type=int,default=2,choices=range(1,5))
 a=ap.parse_args();s=a.source.resolve();d=a.deps.resolve();n=a.ndk_llvm.resolve();out=a.out.resolve();out.mkdir(exist_ok=False)
 lock=json.loads(Path(__file__).with_name('source-lock.json').read_text());pins=json.loads((s/'joint/TARGET-PINS.json').read_text())
 for rel,want in lock['critical_output_sources'].items():
  if sha(s/rel)!=want: raise ValueError('modified source '+rel)
 compiler=d/'exact-clang/bin/clang-21'; tool=sp.check_output([compiler,'--version'],text=True).splitlines()[0]
 if '14054843,' not in tool or '9f872551d3c681d06fd303b36f16ed5c274735eb' not in tool: raise ValueError('incorrect platform clang')
 platform=d/'exact-clang/cxx/include/c++/v1'
 if not re.search(r'^#define _LIBCPP_ABI_NAMESPACE __1$',(platform/'__config_site').read_text(),re.M): raise ValueError('incorrect C++ ABI')
 if not (d/'generated/android/hardware/media/c2/1.0/types.h').is_file():raise ValueError('missing generated platform HIDL')
 base=s/'upstream';j=s/'joint'
 incs=[j/'gate/include',j/'gate',j/'decoder/v4l2/include',j/'decoder/common/include',base/'v4l2/include',base/'components/include',base/'common/include']
 incs += [d/i for i in 'minijail bufferpool c2hidl c2hal-common libhwbinder fmq fmq-base gtest c2base c2mapper foundation media-plugin libchrome generated libhidl-base libhidl-transport codec2-core codec2-vndk ui utils binder-utils math binder libcutils libsystem libhardware libbase liblog-inc libnativewindow nativebase arect gen-aidl/common/inc gen-aidl/graphics/inc binder-ndk-cpp binder-ndk-ndk binder-ndk-platform'.split()]
 for inc in incs:
  if not inc.is_dir():raise ValueError(f'missing include {inc.name}')
 flags=[str(compiler),'--driver-mode=g++','--target=aarch64-linux-android35','--sysroot='+str(n/'sysroot'),'-resource-dir='+str(d/'exact-clang/resdir'),'-nostdinc++','-isystem',str(platform),'-isystem',str(d/'exact-clang/common-headers'),'-std=c++20','-DNDEBUG','-fPIC','-fno-exceptions','-fno-rtti','-O1','-Wall','-Werror','-Wno-unused-parameter','-Wno-sign-compare','-Wno-invalid-specialization','-Wno-inconsistent-missing-override','-Wno-deprecated-enum-enum-conversion','-Wno-deprecated-anon-enum-enum-conversion','-D__ANDROID_VNDK__','-DANDROID_API_LEVEL=37','-DFLAME_LOCAL_KERNEL_RELEASE="'+pins['kernel_release']+'"']+['-I'+str(i) for i in incs]
 names='v4l2/V4L2ComponentCommon v4l2/V4L2ComponentStore v4l2/V4L2DecodeComponent v4l2/V4L2DevicePoller components/VideoDecoder components/VideoFramePool components/ComponentStore components/DecodeComponent v4l2/V4L2ComponentFactory common/Common common/Fourcc common/H264 common/H264NalParser common/HEVCNalParser common/NalParser common/VideoPixelFormat common/VideoTypes components/VideoFrame v4l2/V4L2Decoder v4l2/V4L2Device components/DecodeInterface gate/FlameC2LocalGate harness/c2_local_proof'.split()
 def work(f):
  p=next(p/(f+'.cpp') for p in [s/'local-src',j/'decoder',j,base] if (p/(f+'.cpp')).is_file())
  dest=out/(p.stem+'.o'); extra=['-DFLAME_C2_LOCAL_PROOF'] if p.stem=='V4L2ComponentFactory' else []
  # Stable FILE/LOCATION diagnostics regardless of private workspace path.
  sp.run(flags+[f'-ffile-prefix-map={s}=/flame-r12-local',f'-ffile-prefix-map={d}=/flame-r12-deps']+extra+['-c',str(p),'-o',str(dest)],check=True)
  eh=dest.read_bytes()[:20]
  if eh[:6]!=b'\x7fELF\x02\x01' or int.from_bytes(eh[16:18],'little')!=1 or int.from_bytes(eh[18:20],'little')!=183:raise ValueError('expected AArch64 ET_REL')
  return p.stem,sha(dest)
 with concurrent.futures.ThreadPoolExecutor(a.jobs) as ex: records=dict(ex.map(work,names))
 (out/'objects.json').write_text(json.dumps({'target':'Android AArch64 release-bound local proof only','kernel_release':pins['kernel_release'],'compiler':tool,'objects':records,'public_registered':False,'runtime_tested':False},sort_keys=True,indent=2)+'\n')
 print(f'{len(records)} real local AArch64 objects compiled. Not a link or device receipt.')
if __name__=='__main__':main()
