#!/usr/bin/env python3
"""Retrieve one hash-locked official Android 17 arm64 system link input via HTTP byte ranges. No auth keys required."""
import argparse, hashlib, io, json, os, re, tempfile, zipfile
import urllib.parse as up
import urllib.request as ur
from pathlib import Path
from block_delta import req
VIEWER="https://ci.android.com/builds/submitted/17174557/aosp_cf_arm64_only_phone-userdebug/latest/view/aosp_cf_arm64_only_phone-target_files-17174557.zip"
ARTIFACT="aosp_cf_arm64_only_phone-target_files-17174557.zip"
WANT="5a7865d5da799bc4e80c9ed7675df2de3fd9f21a139786360c3f49cb3f0bd005"
def url_ok(url):
    ent=up.urlsplit(url)
    return ent.scheme=='https' and ent.hostname=='storage.googleapis.com' and ent.port in (None,443) and not ent.username and not ent.password and ent.path.startswith('/android-build/builds/') and ent.path.endswith('/'+ARTIFACT)
def official_url():
    with ur.urlopen(ur.Request(VIEWER,headers={'Accept-Encoding':'identity'}),timeout=45) as v:
        req(v.geturl()==VIEWER,'unexpected artifact viewer redirect')
        data=v.read(100000)
    m=re.search(rb'var JSVariables = (\{[^\r\n]+?\});',data)
    req(m,'official release viewer metadata missing')
    s=json.loads(m.group(1))
    req(s.get('buildId')=='17174557' and s.get('target')=='aosp_cf_arm64_only_phone-userdebug' and s.get('artifact')==ARTIFACT,'wrong AOSP artifact locator')
    u=s['artifactUrl']; req(url_ok(u),'unexpected storage object'); return u
class RangedFile(io.RawIOBase):
    def __init__(self,url):
        self.url=url;self.pos=0;self.size=None;self.total_read=0;self.requests=0
        self._read(0,1)
    def tell(self):return self.pos
    def seekable(self):return True
    def seek(self,off,whence=0):
        pos={0:0,1:self.pos,2:self.size}[whence]+off
        if pos<0:raise OSError('negative seek')
        self.pos=pos;return pos
    def _read(self,lo,n):
        if self.size is not None:n=min(n,self.size-lo)
        if n<=0:return b''
        hi=lo+n-1
        req(0<n<=2*1024*1024 and self.total_read+n<=4*1024*1024 and self.requests<32,'unexpected archive size/decompression request')
        req(url_ok(self.url),'unexpected storage object')
        q=ur.Request(self.url,headers={'Range':f'bytes={lo}-{hi}','Accept-Encoding':'identity'})
        with ur.urlopen(q,timeout=45) as r:
            req(url_ok(r.geturl()) and r.status==206,'server ignored byte range')
            m=re.fullmatch(r'bytes (\d+)-(\d+)/(\d+)',r.headers.get('Content-Range',''))
            req(m and (int(m[1]),int(m[2]))==(lo,hi) and (self.size is None or int(m[3])==self.size),'mismatched byte range')
            self.size=int(m[3]);req(self.size==2645684506,'wrong build artifact size')
            b=r.read(n+1); req(len(b)==n,'short or oversized range response')
        self.total_read+=n;self.requests+=1;return b
    def read(self,n=-1):
        if n<0:n=self.size-self.pos
        b=self._read(self.pos,n);self.pos+=len(b);return b
def fetch(dest):
    req(not dest.exists() and not dest.is_symlink() and dest.parent.is_dir(),'choose new file under existing directory')
    src=RangedFile(official_url())
    with zipfile.ZipFile(src) as arc:
        rel='SYSTEM/lib64/liblog.so'; entries=[x for x in arc.infolist() if x.filename==rel]
        req(len(entries)==1 and entries[0].file_size==102632 and entries[0].compress_size==33574,'different liblog archive member')
        b=arc.read(entries[0])
    req(hashlib.sha256(b).hexdigest()==WANT and b[:6]==b'\x7fELF\x02\x01' and int.from_bytes(b[18:20],'little')==183,'wrong target library')
    with tempfile.TemporaryDirectory(dir=dest.parent) as d:
        f=Path(d)/'liblog.so';f.write_bytes(b);os.link(f,dest)
    print(f'SHA-256 {WANT}  {len(b)} bytes; {src.total_read} archive bytes transferred. Private local link input only.')
if __name__=='__main__':
    a=argparse.ArgumentParser(description=__doc__);a.add_argument('new_output',type=Path);fetch(a.parse_args().new_output)
