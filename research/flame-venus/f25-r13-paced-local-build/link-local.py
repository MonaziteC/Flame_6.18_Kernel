#!/usr/bin/env python3
"""Link exact local-only AVC proof; refuse unverified objects, libraries, and optional activation."""
from pathlib import Path
import argparse,hashlib,json,re,subprocess,tempfile
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def verify(p,expected):
 if not p.is_file() or sha(p)!=expected: raise ValueError('input is not reviewed: '+p.name)
def main():
 g=argparse.ArgumentParser(description=__doc__)
 for f in ('source','objects','archives','vendor_lib64','system_liblog','ndk_llvm','out'): g.add_argument(f,type=Path)
 g.add_argument('--joint',action='store_true',help='Require the separate R13 joint gate and its reviewed canonical output')
 a=g.parse_args();s,o,ar,v,lg,n,out=[getattr(a,k).resolve() for k in ('source','objects','archives','vendor_lib64','system_liblog','ndk_llvm','out')]; lock=json.loads(Path(__file__).with_name('target-lock.json').read_text());src_lock=json.loads(Path(__file__).with_name('source-lock.json').read_text())
 pin=s/'joint/TARGET-PINS.json';verify(pin,src_lock['repository_inputs']['f25-r12-c2-first-au/TARGET-PINS.json']);p=json.loads(pin.read_text())
 if out.exists() or lock['runtime_tested'] or lock['public_registered'] or lock['kernel_release']!=p['kernel_release']:raise ValueError('new output / local-only candidate required')
 if a.joint:
  j=json.loads(Path(__file__).with_name('joint-lock.json').read_text())
  if j['kernel_release']!='6.18.39-4k-g3dd93d5f1d92-dirty-f25-r13-joint' or j['native_receipt_path']!='/data/local/tmp/flame-r13-native-c2.proof' or j['public_registered'] or j['runtime_tested']:raise ValueError('wrong R13 joint profile')
  lock=dict(lock,objects={**lock['objects'],'FlameC2LocalGate':j['gate_object_sha256']},elf_sha256=j['elf_sha256'],elf_bytes=j['elf_bytes'])
  p=dict(p,kernel_release=j['kernel_release'],native_receipt_path=j['native_receipt_path'])
 names='V4L2ComponentCommon V4L2ComponentStore V4L2DecodeComponent V4L2DevicePoller VideoDecoder VideoFramePool ComponentStore DecodeComponent V4L2ComponentFactory Common Fourcc H264 H264NalParser HEVCNalParser NalParser VideoPixelFormat VideoTypes VideoFrame V4L2Decoder V4L2Device DecodeInterface FlameC2LocalGate c2_local_proof'.split()
 objs=[o/(k+'.o') for k in names];ars=[ar/k for k in ['libflame-chrome-source.a','libflame-event-source.a','libflame-b64-source.a']]
 for k,x in zip(names,objs):verify(x,lock['objects'][k])
 measured={x.name:sha(x) for x in ars}
 if measured!=lock['archives']:
  if a.joint or measured!=lock['original_build']['archives']:raise ValueError('unreviewed library builds')
  lock=dict(lock,**lock['original_build'])
 for x in ars:verify(x,lock['archives'][x.name])
 libs=[v/k for k in sorted(p['vendor_direct_link_inputs_sha256'])]
 for x in libs:verify(x,p['vendor_direct_link_inputs_sha256'][x.name])
 verify(lg,p['system_liblog_link_input_sha256'])
 out.parent.mkdir(parents=True,exist_ok=True)
 with tempfile.TemporaryDirectory(dir=out.parent) as t:
  exe=Path(t)/'flame_c2_probe'
  subprocess.run([n/'bin/aarch64-linux-android35-clang++','-nostdlib++','-pie','-Wl,-z,defs,--no-undefined,--as-needed,-z,relro,-z,now,-z,noexecstack,--allow-shlib-undefined,--gc-sections,--exclude-libs,ALL','-o',exe,*objs,'-Wl,--start-group',*ars,'-Wl,--end-group',*libs,lg,'-ldl','-lm','-lc'],check=True)
  verify(exe,lock['elf_sha256']);blob=exe.read_bytes()
  if blob[:6]!=b'\x7fELF\x02\x01' or blob[16:20]!=bytes([3,0,183,0]): raise ValueError('not an AArch64 PIE')
  dyn=subprocess.check_output(['readelf','-Wd',exe],text=True)
  needed=re.findall(r'\(NEEDED\).*\[(.*)\]',dyn)
  if needed!=p['direct_needed'] or re.search(r'RPATH|RUNPATH|TEXTREL',dyn) or 'BIND_NOW' not in dyn:raise ValueError('dynamic link verification failed')
  phdr=subprocess.check_output(['readelf','-Wl',exe],text=True)
  if 'GNU_RELRO' not in phdr or 'Requesting program interpreter: /system/bin/linker64' not in phdr or not re.search(r'GNU_STACK.* RW ',phdr):raise ValueError('hardening or interpreter mismatch')
  syms=subprocess.check_output(['nm','-D',exe],text=True)
  if re.search(r'InputBufferManager|registerAsService|addWithChain',syms) or 'flame_venus9kVerifiedE' in subprocess.check_output(['nm',exe],text=True):raise ValueError('public service path present')
  for key in ('kernel_release','native_receipt_path'):
   if p[key].encode()+b'\0' not in blob:raise ValueError('missing original local gate '+key)
  if a.joint and (b'6.18.39-4k-g3dd93d5f1d92-dirty-f25-r12-ssc-venus' in blob or b'/data/local/tmp/flame-r12-native-c2.proof' in blob):raise ValueError('stale R12 gate in joint binary')
  # Exclusive publication, without clobbering an existing package.
  import os
  os.link(exe,out)
 print(sha(out),out.stat().st_size,('linked R13 joint release-bound local probe only' if a.joint else 'linked R12 release-bound local probe only')+'; not an installed/public decoder')
if __name__=='__main__':main()
