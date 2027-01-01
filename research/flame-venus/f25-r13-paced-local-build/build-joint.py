#!/usr/bin/env python3
"""Generate the R13-specific source and receipt helper; recompile only the release-bound AArch64 gate."""
import argparse,hashlib,json,shutil,subprocess,tempfile
from pathlib import Path
from assemble import checked
HERE=Path(__file__).resolve().parent
OLD='6.18.39-4k-g3dd93d5f1d92-dirty-f25-r12-ssc-venus'
NEW='6.18.39-4k-g3dd93d5f1d92-dirty-f25-r13-joint'
OLD_PROOF='/data/local/tmp/flame-r12-native-c2.proof'
PROOF='/data/local/tmp/flame-r13-native-c2.proof'
def once(s,old,new):
 if s.count(old)!=1:raise ValueError('unreviewed preimage')
 return s.replace(old,new)
def source_gate(gate):
 f=gate/'FlameC2LocalGate.cpp';checked(f,'906b00e736a7dc31935c5a1d3b78b54085e447a316f6b506052d40550550cfcc')
 text=once(f.read_text(),OLD_PROOF,PROOF);text=once(text,'#error exact reviewed R12 kernel.release required','#error exact reviewed R13 kernel.release required')
 return text
def helper(venus,elf,byte_count):
 f=venus/'f25-r12-joint-host/C2/LocalCodec2.ps1';checked(f,'9382b8015af96d926685b92fe0d7088cfff4901f3146a51625c1fd1d3bef7a2a')
 s=f.read_text()
 for before,after in [('Source-only R12','Source-only R13'),('Invoke-R12LocalCodec2','Invoke-R13LocalCodec2'),(OLD_PROOF,PROOF),('633c8df48e1f252a29c977a8387cba90878456e980176c2d04c76e0bebc35c66',elf),("'992512'",repr(str(byte_count)))]:s=once(s,before,after)
 needle=" $proofRemote='"+PROOF+"'"
 return once(s,needle,f" Need ($release.kernel_release -ceq '{NEW}') 'Wrong R13 joint kernel identity'\n"+needle)
def compile_gate(gate,source,d,ndk,out):
 tool=d/'exact-clang'
 compiler=tool/'bin/clang-21';tools=json.loads((HERE/'deps-lock.json').read_text())['tool_digests'];checked(compiler,tools['clang-21'])
 flags=['--driver-mode=g++','--target=aarch64-linux-android35','--sysroot='+str(ndk/'sysroot'),'-resource-dir='+str(tool/'resdir'),'-nostdinc++','-isystem',tool/'cxx/include/c++/v1','-isystem',tool/'common-headers','-std=c++20','-DNDEBUG','-fPIC','-fno-exceptions','-fno-rtti','-O1','-Wall','-Werror','-Wno-unused-parameter','-D__ANDROID_VNDK__','-DANDROID_API_LEVEL=37','-DFLAME_LOCAL_KERNEL_RELEASE="'+NEW+'"','-I',gate,'-I',gate/'include',f'-ffile-prefix-map={gate}=/flame-r13-gate',f'-ffile-prefix-map={source.parent}=/flame-r13-rebind',f'-ffile-prefix-map={d}=/flame-r12-deps']
 subprocess.run([compiler,*flags,'-c',source,'-o',out],check=True)
def main():
 g=argparse.ArgumentParser(description=__doc__)
 for n in ['venus','source','deps','ndk_llvm','r12_objects','new_out']:g.add_argument(n,type=Path)
 a=g.parse_args();v,s,d,n,o,out=[getattr(a,k).resolve() for k in ['venus','source','deps','ndk_llvm','r12_objects','new_out']]
 if out.exists():raise ValueError('new empty output required')
 gate=s/'joint/gate';locks=json.loads((HERE/'source-lock.json').read_text())['repository_inputs']
 for k,h in locks.items():
  if k.startswith('f25-r12-c2-first-au/gate/'):checked(gate/k.split('f25-r12-c2-first-au/gate/')[1],h)
 profile=json.loads((HERE/'joint-lock.json').read_text());base=json.loads((HERE/'target-lock.json').read_text())
 if profile['kernel_release']!=NEW or profile['native_receipt_path']!=PROOF:raise ValueError('wrong reviewed gate')
 out.parent.mkdir(parents=True,exist_ok=True)
 with tempfile.TemporaryDirectory(dir=out.parent) as t:
  t=Path(t);target=t/'candidate';target.mkdir()
  for k,h in base['objects'].items():
   f=o/(k+'.o');checked(f,h)
   if k!='FlameC2LocalGate':shutil.copyfile(f,target/f.name)
  gf=target/'FlameC2LocalGate.cpp';gf.write_text(source_gate(gate));checked(gf,profile['source_sha256'])
  compile_gate(gate,gf,d,n,target/'FlameC2LocalGate.o');checked(target/'FlameC2LocalGate.o',profile['gate_object_sha256'])
  host=target/'LocalCodec2.ps1';host.write_bytes(helper(v,profile['elf_sha256'],profile['elf_bytes']).encode('utf-8'));checked(host,profile['helper_sha256'])
  target.rename(out)
 print('22 unchanged target objects, one freshly compiled strict R13 gate. No phone, public registration, or claim of decoded frames.')
if __name__=='__main__':main()
