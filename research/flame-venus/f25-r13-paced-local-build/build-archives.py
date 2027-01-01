#!/usr/bin/env python3
"""Build the original 254+24+1 source archive closure, preserving canonical diagnostic filenames."""
import argparse,hashlib,json,runpy,sys,tempfile
from pathlib import Path
import subprocess
def diagnostic_prefix(existing,expected_sha):
 if existing is None: return '/flame-r12-deps'
 b=existing.read_bytes()
 if hashlib.sha256(b).hexdigest()!=expected_sha:raise ValueError('not the reviewed original build')
 tail=b'/libchrome/base/memory/ref_counted.h'
 words={w[:-len(tail)] for w in b.split(b'\0') if w.endswith(tail) and w.startswith(b'/')}
 if len(words)!=1:raise ValueError('unambiguous source diagnostic path required')
 prefix=words.pop().decode('ascii')
 if len(prefix)>128 or '..' in Path(prefix).parts or not all(c.isalnum() or c in '-_/.' for c in prefix):raise ValueError('non-canonical source diagnostic path')
 return prefix
def main():
 ap=argparse.ArgumentParser();ap.add_argument('venus',type=Path);ap.add_argument('deps',type=Path);ap.add_argument('ndk_llvm',type=Path);ap.add_argument('new_out',type=Path);ap.add_argument('--match-existing',type=Path,help='Optional: read only the absolute diagnostic prefix from the reviewed original ELF for exact replay. Default is canonical source paths.');ap.add_argument('--jobs',type=int,default=2,choices=range(1,5));a=ap.parse_args()
 d=a.deps.resolve();n=a.ndk_llvm.resolve();script=a.venus.resolve()/'f25-codec2-mmap/scripts/build-vendor-static.py';lock=json.loads(Path(__file__).with_name('source-lock.json').read_text());expected=lock['repository_inputs']['f25-codec2-mmap/scripts/build-vendor-static.py']
 if hashlib.sha256(script.read_bytes()).hexdigest()!=expected:raise ValueError('wrong compiler recipe')
 src=script.read_text()
 before="z=subprocess.run(cmd+['-c',str(src),'-o',str(dst)],capture_output=True,text=True)"
 if src.count(before)!=1:raise ValueError('unexpected compiler recipe')
 # Preserve the exact __FILE__ strings in the reviewed private archive, avoiding private source paths.
 pinned=json.loads(Path(__file__).with_name('target-lock.json').read_text())
 prefix=diagnostic_prefix(a.match_existing,pinned['original_build']['elf_sha256'])
 to=repr('-ffile-prefix-map='+str(d)+'='+prefix)
 src=src.replace(before,"z=subprocess.run(cmd+["+to+",'-c',str(src),'-o',str(dst)],capture_output=True,text=True)")
 tool=d/'exact-clang'
 inc=[d/i for i in 'libnativewindow libsystem libcutils libbase liblog-inc libchrome libhidl-base gtest modp_b64 nativebase arect'.split()]+[tool/'cxx/include/c++/v1',d/'libchrome/third_party/ashmem',d/'libchrome/third_party/modp_b64',d/'libevent/include',d/'libevent']
 args=['--chrome',d/'libchrome','--event',d/'libevent','--modp',d/'modp_b64','--jni',d/'jni','--ndk',n,'--clang',tool/'bin/clang-21','--resource',tool/'resdir','--platform-cxx',tool/'common-headers','--out',a.new_out.resolve(),'--jobs',str(a.jobs)]+sum((['--include',p] for p in inc),[])
 with tempfile.TemporaryDirectory() as t:
  p=Path(t)/'build.py';p.write_text(src);subprocess.run([sys.executable,p,*args],check=True)
if __name__=='__main__':main()
