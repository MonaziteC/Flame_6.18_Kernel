#!/usr/bin/env python3
# SPDX-License-Identifier: BSD-3-Clause
"""Real codec2 vendor-source executable. Requires authorized local vendor DSOs
and matching system liblog; no reference system libchrome/event and no mocks.
Default evidence gate must be 0 in read-only ELF storage.
"""
import argparse,hashlib,struct,subprocess
from pathlib import Path as P
p=argparse.ArgumentParser()
for x in ('objects','archives','vendor','system-liblog','ndk','out'):p.add_argument('--'+x,type=P,required=True)
a=p.parse_args();o,v,n,d,l,ar=[getattr(a,x).resolve() for x in ('out','vendor','ndk','objects','system_liblog','archives')];assert not o.exists()
names=('FlameVenusVerified','V4L2ComponentCommon','V4L2ComponentStore','V4L2DecodeComponent','V4L2Decoder','V4L2Device','V4L2DevicePoller','VideoDecoder','VideoFramePool','service','ComponentStore','DecodeComponent','DecodeInterface','V4L2ComponentFactory','Common','Fourcc','H264','H264NalParser','HEVCNalParser','NalParser','VideoPixelFormat','VideoTypes','VideoFrame')
objs=[d/(x+'.o') for x in names];assert len(list(d.glob('*.o')))==23 and all(x.is_file() for x in objs)
archives=[ar/f'libflame-{x}-source.a' for x in ('chrome','event','b64')];assert all(x.is_file() for x in archives)
needed=('android.hardware.media.c2@1.0.so','libavservices_minijail.so','libc++.so','libcodec2_hidl@1.0.so','libcodec2_vndk.so','libcutils.so','libhidlbase.so','libsfplugin_ccodec_utils.so','libstagefright_foundation.so','libui.so','libutils.so');libs=[v/x for x in needed];assert all(x.is_file() for x in libs) and l.is_file()
cmd=[str(n/'bin/aarch64-linux-android35-clang++'),'-nostdlib++','-pie','-Wl,-z,defs,--no-undefined,--as-needed,-z,relro,-z,now,-z,noexecstack,--allow-shlib-undefined,--gc-sections,--exclude-libs,ALL','-o',str(o)]+list(map(str,objs))+['-Wl,--start-group']+list(map(str,archives))+['-Wl,--end-group']+list(map(str,libs))+[str(l),'-ldl','-lm','-lc']
subprocess.run(cmd,check=True)
reader=str(n/'bin/llvm-readelf');dd=subprocess.check_output([reader,'-d',o],text=True);assert 'libchrome.so' not in dd and 'libevent.so' not in dd and 'RPATH' not in dd and 'RUNPATH' not in dd;print(dd)
b=o.read_bytes();e=struct.unpack_from('<16sHHIQQQIHHHHHH',b,0);assert e[0][:6]==b'\x7fELF\x02\x01' and e[1]==3 and e[2]==183
sh=[struct.unpack_from('<IIQQQQIIQQ',b,e[6]+i*e[11]) for i in range(e[12])];verified=False
for s in sh:
 if s[1]!=2:continue
 st=sh[s[6]];names=b[st[4]:st[4]+st[5]]
 for k in range(s[4],s[4]+s[5],s[9]):
  name,info,other,ndx,val,size=struct.unpack_from('<IBBHQQ',b,k);nm=names[name:names.find(b'\0',name)]
  if nm==b'_ZN7android11flame_venus9kVerifiedE':
   q=sh[ndx];assert size==1 and b[q[4]+val-q[3]]==0 and not(q[2]&1);verified=True
assert verified,'default evidence gate must be explicitly disabled, not stripped or enabled'
print('AArch64 PIE, kVerified read-only false; no runtime proof',hashlib.sha256(b).hexdigest())
