#!/usr/bin/env python3
# SPDX-License-Identifier: BSD-3-Clause
"""Build 23 actual C2 platform objects with exact e121 libchrome source headers.
No mock headers, no platform DSO substitution; include roots are real API37
Codec2, HIDL generated, native graphics, binder, Stagefright, FMQ etc.
"""
import argparse,subprocess,hashlib,concurrent.futures as cf
from pathlib import Path as P
p=argparse.ArgumentParser()
for x in ('source','chrome','clang','ndk','resource','platform-cxx','out'):p.add_argument('--'+x,type=P,required=True)
p.add_argument('--include',type=P,action='append',default=[]);p.add_argument('--jobs',type=int,default=3)
a=p.parse_args();assert 1<=a.jobs<=4
r,c,d,n,res,cxx,o=[getattr(a,x).resolve() for x in ('source','chrome','clang','ndk','resource','platform_cxx','out')];assert not o.exists();o.mkdir(parents=True)
assert subprocess.check_output(['git','hash-object',c/'base/callback_internal.h'],text=True).strip()=='07c3dc4985dfa0966526b4b201335dfe977c9264'
src=['v4l2/V4L2Decoder.cpp','v4l2/V4L2Device.cpp','v4l2/V4L2DevicePoller.cpp','v4l2/V4L2DecodeComponent.cpp','v4l2/V4L2ComponentStore.cpp','v4l2/V4L2ComponentCommon.cpp','v4l2/V4L2ComponentFactory.cpp','components/VideoFramePool.cpp','components/VideoFrame.cpp','components/VideoDecoder.cpp','components/DecodeComponent.cpp','components/DecodeInterface.cpp','components/ComponentStore.cpp','common/FlameVenusVerified.cpp','service/service.cpp']+['common/'+x+'.cpp' for x in ('Common','Fourcc','H264','H264NalParser','HEVCNalParser','NalParser','VideoPixelFormat','VideoTypes')];assert len(src)==23
args=[str(d),'--driver-mode=g++','--target=aarch64-linux-android35','--sysroot='+str(n/'sysroot'),'-resource-dir='+str(res),'-nostdinc++','-isystem',str(cxx),'-std=c++20','-DNDEBUG','-fPIC','-fno-exceptions','-fno-rtti','-O1','-Wall','-Werror','-Wno-unused-parameter','-Wno-sign-compare','-Wno-invalid-specialization','-Wno-inconsistent-missing-override','-Wno-deprecated-enum-enum-conversion','-Wno-deprecated-anon-enum-enum-conversion','-D__ANDROID_VNDK__','-DANDROID_API_LEVEL=37','-DV4L2_CODEC2_SERVICE_V4L2_STORE']
args+=sum((['-I',str(x)] for x in [r/'v4l2/include',r/'components/include',r/'common/include',c,*[x.resolve() for x in a.include]]),[])
def work(x):
 v=r/x;t=o/(v.stem+'.o');z=subprocess.run(args+['-c',str(v),'-o',str(t)],capture_output=True,text=True);t.with_suffix('.log').write_text(z.stdout+z.stderr);return x,t,z.returncode
with cf.ThreadPoolExecutor(max_workers=a.jobs) as pool:result=list(pool.map(work,src))
failed=[x for x,t,rc in result if rc];assert not failed,failed
for x,t,rc in result:print(x,hashlib.sha256((r/x).read_bytes()).hexdigest(),t.name,hashlib.sha256(t.read_bytes()).hexdigest())
