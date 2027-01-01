#!/usr/bin/env python3
"""Compile the actual gate for the Linux host; negative tests finish before device access."""
import argparse,importlib.util,json,os,subprocess,tempfile
from pathlib import Path
from assemble import checked
HERE=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('joint',HERE/'build-joint.py');joint=importlib.util.module_from_spec(spec);spec.loader.exec_module(joint)
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('source',type=Path);a=p.parse_args();gate=a.source.resolve()/'joint/gate';lock=json.loads((HERE/'joint-lock.json').read_text())
 with tempfile.TemporaryDirectory() as t:
  t=Path(t);cpp=t/'gate.cpp';cpp.write_text(joint.source_gate(gate));checked(cpp,lock['source_sha256'])
  test=t/'test.cpp';test.write_text('''#include "FlameC2LocalGate.h"
#include <v4l2_codec2/common/FlameVenusVerified.h>
int main(){
 const char *boot="00112233-4455-6677-8899-aabbccddeeff",*node="/dev/video16",*p="456";
 if(flameC2AcceptNativeProof(boot,"NEWRELEASE",node,p,"OLDPROOF"))return 1;
 if(flameC2AcceptNativeProof(boot,"OLDRELEASE",node,p,"NEWPROOF"))return 2;
 return android::flame_venus::localProofGate() ? 3:0;
}'''.replace('NEWRELEASE',joint.NEW).replace('OLDRELEASE',joint.OLD).replace('OLDPROOF',joint.OLD_PROOF).replace('NEWPROOF',joint.PROOF))
  flags=['c++','-std=c++20','-O1','-g','-fsanitize=address,undefined','-fno-omit-frame-pointer','-no-pie','-I',gate,'-I',gate/'include']
  subprocess.run([*flags,'-DFLAME_LOCAL_KERNEL_RELEASE="'+joint.NEW+'"',test,cpp,'-o',t/'gate-test'],check=True)
  env={**os.environ,'ASAN_OPTIONS':'detect_leaks=0','UBSAN_OPTIONS':'halt_on_error=1'}
  r=subprocess.run([t/'gate-test'],text=True,capture_output=True,check=True,env=env)
  if [l.split('stage=')[-1].split()[0] for l in r.stderr.splitlines()]!=['local_only_once','exact_args']:raise ValueError('actual gate did not stop at pre-I/O identity checks')
  input_file=gate/'test_receipt.cpp';source=json.loads((HERE/'source-lock.json').read_text())['repository_inputs'];checked(input_file,source['f25-r12-c2-first-au/gate/test_receipt.cpp'])
  s=joint.once(input_file.read_text(),joint.OLD,joint.NEW)
  anchor=' cout<<"PASS "<<checks'
  s=joint.once(s,anchor,' {auto previous=good;replaceOne(previous,kernel,"'+joint.OLD+'");test(previous,false);}\n'+anchor)
  test.write_text(s);subprocess.run([*flags,test,'-o',t/'receipt-test'],check=True)
  rc=subprocess.check_output([t/'receipt-test'],text=True,env=env)
  if 'PASS 26 synthetic native-receipt parser cases' not in rc:raise ValueError('missing expected synthetic parser result')
  print('Actual gate rejected old path and old kernel argument before any device read or write, remained disarmed. '+rc.strip())
if __name__=='__main__':main()
