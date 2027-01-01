#!/usr/bin/env python3
"""Fetch only the official Google build-tool/platform archives and extract the six exact Linux inputs.
Does not install to an SDK, use an app signing key, run an executable, or touch a phone."""
import argparse,hashlib,json,os,shutil,sys,tempfile,urllib.request,zipfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent.parent/'f25-r13-inputs'))
from recover_inputs import publish_dir
from block_delta import req
ROOT='https://dl.google.com/android/repository/'
# Official sdkmanager repository index pins the archive length and SHA1; every extracted
# input is additionally SHA256-locked to the compiler artifacts used by build_app.sh.
DATA={
 'platform-37.0_r02.zip':(67281901,'ed8ebf7f8822a4de5686d427f237d2fa30ff7410',{'android.jar':'bf1b4387cc7ca94fc6ef684f040d9d16fbf16248e181819f020736ea2053f177'}),
 'build-tools_r37_linux.zip':(66135704,'70954e99f4c3d9d46ee70fa32624672fe7cd6ebe',{'aapt2':'0f1c0e560f99db510a76ebc99ad5c3e68438f62e8e8617018a716ca4a589a699','zipalign':'0859ed6e59d3ded7519cd6e6409c0d9ce914af0e09dadc2dce7965ee2e991852','apksigner.jar':'2defad215d7ff52968a409cde528cdaef7918b115e276b8e3378ca7a178e4180','d8.jar':'a26ee56252adcff6752c379ae255a0ad538ebec60189e078ec6855487107637d','libc++.so':'9d4c9036e8eca07cb7cf161128c362e8e5550ede7cd7f99078d559c14a5fdf9a'})}
def fetch(dest):
 req(dest.parent.is_dir() and not dest.exists() and not dest.is_symlink(),'new SDK directory required')
 with tempfile.TemporaryDirectory(dir=dest.parent) as w:
  out=Path(w)/'sdk';out.mkdir(mode=0o700)
  for ar,(num,old,files) in DATA.items():
   with tempfile.TemporaryFile(dir=w) as f:
    with urllib.request.urlopen(ROOT+ar,timeout=60) as rd:
     for chunk in iter(lambda:rd.read(1<<20),b''):
      req(f.tell()+len(chunk)<=num,'archive exceeds pinned size');f.write(chunk)
    req(f.tell()==num,'truncated archive');f.seek(0);req(hashlib.file_digest(f,'sha1').hexdigest()==old,'official archive mismatch');f.seek(0)
    with zipfile.ZipFile(f) as z:
     for n,dig in files.items():
      ns=[m for m in z.infolist() if Path(m.filename).name==n and not m.is_dir()]
      req(len(ns)==1 and ns[0].file_size<=64<<20,'missing or duplicate SDK member')
      dst=out/n
      with z.open(ns[0]) as rd,dst.open('xb') as wr:shutil.copyfileobj(rd,wr,1<<20)
      with dst.open('rb') as rd:req(hashlib.file_digest(rd,'sha256').hexdigest()==dig,'wrong input '+n)
      dst.chmod(0o700 if n in ('aapt2','zipalign') else 0o600)
  publish_dir(out,dest)
if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('destination',type=Path);fetch(p.parse_args().destination)
