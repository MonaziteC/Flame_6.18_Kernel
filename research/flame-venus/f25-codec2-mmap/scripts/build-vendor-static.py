#!/usr/bin/env python3
# SPDX-License-Identifier: BSD-3-Clause
"""Compile exact native Chromium base subset and event/modp from pinned public sources.
Every selected source must compile. No system libchrome, no guessed shim.
Requires genuine matching platform C++ headers and Android NDK C sysroot.
"""
import argparse,concurrent.futures as cf,hashlib,json,re,subprocess
from pathlib import Path as P
ap=argparse.ArgumentParser()
for x in ('chrome','event','modp','jni','ndk','clang','resource','platform-cxx','out'):ap.add_argument('--'+x,required=True,type=P)
ap.add_argument('--include',action='append',type=P,default=[]);ap.add_argument('--jobs',type=int,default=3)
a=ap.parse_args();assert 1<=a.jobs<=4
c,e,b,g,n,d,resource,cxx,o=[getattr(a,x).resolve() for x in ('chrome','event','modp','jni','ndk','clang','resource','platform_cxx','out')]
assert not o.exists();o.mkdir(parents=True);obj=o/'obj';obj.mkdir()
assert subprocess.check_output(['git','hash-object',c/'base/callback_internal.h'],text=True).strip()=='07c3dc4985dfa0966526b4b201335dfe977c9264'
assert subprocess.check_output(['git','hash-object',c/'base/memory/weak_ptr.h'],text=True).strip()=='6b94b0e8c297f8a99d33796a0b4c3a5dbf330a4a'
cc=n/'bin/aarch64-linux-android35-clang';cx=[str(d),'--driver-mode=g++','--target=aarch64-linux-android35','--sysroot='+str(n/'sysroot'),'-resource-dir='+str(resource),'-nostdinc++','-isystem',str(cxx)]
common=['-O2','-DNDEBUG','-D__ANDROID_VNDK__','-fPIC','-ffunction-sections','-fdata-sections','-fvisibility=hidden','-D_GNU_SOURCE=1','-Wall','-Wno-unused-parameter','-Wno-deprecated-declarations','-Wno-implicit-fallthrough','-Wno-implicit-int-float-conversion','-Wno-missing-field-initializers','-Wno-invalid-specialization']
incs=sum((['-I',str(h)] for h in [c,g,e/'include',b,b/'modp_b64',*[x.resolve() for x in a.include]]),[])
bp=(c/'Android.bp').read_text();names=[]
for var in ('libchromeCommonSrc','libchromeLinuxSrc','libchromeAndroidSrc'):
 names+=re.findall(r'"(base/[^"\n]+\.(?:cc|c))"',re.search(r'\b'+var+r'\s*=\s*\[(.*?)\]',bp,re.S).group(1))
chrome=list(dict.fromkeys(names));assert len(chrome)==254
bp=(e/'Android.bp').read_text();event=list(dict.fromkeys(re.findall(r'"([^"\n]+\.c)"',re.search(r'\bsrcs\s*:\s*\[(.*?)\]',bp,re.S).group(1))+['epoll.c']));assert len(event)==24
tasks=[('chrome',c,x) for x in chrome]+[('event',e,x) for x in event]+[('b64',b,'modp_b64.cc')];assert len(tasks)==279
# Same deterministic ordering as the verified sparse build.
tasks.sort(key=lambda t: (t[0]!='event', 0 if any(w in t[2] for w in ('callback_internal','weak_ptr','ref_counted','message_loop','threading/thread','sequenced_task_runner')) else 1, str(t[1]/t[2])))
def run(t):
 k,r,rel=t;src=r/rel;dst=obj/(k+'-'+rel.replace('/','_')+'.o')
 if k=='event':cmd=[str(cc),'-O2','-DNDEBUG','-fPIC','-ffunction-sections','-fdata-sections','-fvisibility=hidden','-D_BSD_SOURCE','-D_GNU_SOURCE=1','-Wno-strict-aliasing','-Wno-unused-parameter','-I'+str(e/'include'),'-I'+str(e/'compat'),'-I'+str(e)]
 elif src.suffix=='.c':cmd=[str(cc)]+common+incs
 else:cmd=cx+['-std=c++20','-fno-exceptions','-fno-rtti']+common+incs
 z=subprocess.run(cmd+['-c',str(src),'-o',str(dst)],capture_output=True,text=True)
 dst.with_suffix('.log').write_text(z.stdout+z.stderr);return k,rel,dst,z.returncode
with cf.ThreadPoolExecutor(max_workers=a.jobs) as pool:result=list(pool.map(run,tasks))
failed=[(k,x,rc) for k,x,_,rc in result if rc];assert not failed,failed
for k in ('chrome','event','b64'):
 target=o/('libflame-'+k+'-source.a');files=[str(v) for kk,_,v,rc in result if kk==k]
 subprocess.run([str(n/'bin/llvm-ar'),'rcsD',str(target)]+files,check=True)
 print(target.name,hashlib.sha256(target.read_bytes()).hexdigest(),len(files))
print('279/279 source objects compiled; final executable link still required')
