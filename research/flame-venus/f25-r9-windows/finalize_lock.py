#!/usr/bin/env python3
"""Finalize only a separate, already staged, reviewed R9 Windows source directory.
No ZIP packaging, no device tools, no boot payload generation. Root supplies actual
approved RAM SHA and release independently obtained after final kit verification.
"""
import argparse, hashlib, json, os, pathlib, re
P=pathlib.Path
ANCHOR="@FINAL_LOCK_SHA256@"
LOADER='0d59ef26bbf70e63d68a53dd1d30cab0590c1a7315c6183d2a0a216bb731badc'
OLD_RAM='4bdd74448adb1ab9a36cabdadeaf0f81efa1ce8c84d71b1c598c11f25cdeb5c8'
VENDOR='f87912ca40bccb2f6b686c189f8ae05501c944bbe681c9233b17946755e27fe9'
SIZE=941215744
B={
 'R7':('be1d41f0f6f2a670fd80a9003e4611934d1d8ce1ed8ea72dd0ae9f6dc9669b53','a9ff607830de9624badd0a53e3e568b83d691e5bca58a8d79b1b941e1262865d',2583000,630),
 'R8':('22a7835cc9990e2847331b698c2ddf7f8ee7c6a85288d9fe32d178a12fceac24','6cc508aac0794d22e8e3fa44105d366d90b3a3857b16496c9d0f529a116ad1e5',2599400,634),
}
def check(ok,msg):
    if not ok: raise ValueError(msg)
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def h(b):return hashlib.sha256(b).hexdigest()
def exact(p,expected,size):
    check(p.is_file() and not p.is_symlink() and p.stat().st_size==size and sha(p)==expected,'wrong exact file: '+str(p))
def manifest(release,ram_sha,ram_size):
    check(re.fullmatch(r'[A-Za-z0-9._+-]{1,120}',release) and re.search(r'f25-r9(?:-|$)',release),'wrong release')
    check(re.fullmatch(r'[0-9a-f]{64}',ram_sha) and ram_sha not in (OLD_RAM,'0'*64),'invalid RAM SHA')
    check(type(ram_size) is int and 0<ram_size<=268435456,'invalid RAM size')
    return dict(format=1,status='R9_DIAGNOSTIC_LOCKED',kernel_release=release,
                vendor=dict(bytes=SIZE,sha256=VENDOR),
                sources={k:dict(sha256=v[0],delta_sha256=v[1],delta_bytes=v[2],records=v[3]) for k,v in B.items()},
                kit={'1-loader.img':dict(bytes=610304,sha256=LOADER),'2-ram.img':dict(bytes=ram_size,sha256=ram_sha)})
def prepare(package,release,ram_sha,ram_size):
    lock=manifest(release,ram_sha,ram_size)
    common=package/'Common.ps1';lp=package/'release-lock.json'
    check(package.is_dir() and package.resolve()!=P(__file__).resolve().parent,'finalize only separate staging directory, not source template')
    check(not lp.exists() and not lp.is_symlink(),'release lock must not exist')
    for filename in ('Common.ps1','Flash.ps1','Boot.ps1','01-Flash-R9.cmd','02-Boot-R9.cmd','Restore-R7.cmd','Restore-R8.cmd'):
        p=package/filename;check(p.is_file() and not p.is_symlink(),f'missing or linked {filename}')
    s=common.read_bytes()
    check(s.count(ANCHOR.encode())==1,'missing/duplicate Common lock anchor')
    for k,(_,digest,n,records) in B.items():
        check(n==records*4100,'bad embedded records');exact(package/f'{k.lower()}-to-r9.delta.bin',digest,n)
    for name,e in lock['kit'].items():exact(package/'kit'/name,e['sha256'],e['bytes'])
    raw=(json.dumps(lock,indent=2)+'\n').encode()
    patched=s.replace(ANCHOR.encode(),h(raw).encode())
    return common,lp,raw,patched
def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--package',required=True,type=P)
    ap.add_argument('--kernel-release',required=True)
    ap.add_argument('--ram-sha256',required=True)
    ap.add_argument('--ram-bytes',required=True,type=int)
    a=ap.parse_args()
    common,lp,raw,patched=prepare(a.package,a.kernel_release,a.ram_sha256,a.ram_bytes)
    # Write only final lock and source anchor in the separate reviewed staging directory.
    tmp=common.with_name('.Common.ps1.locktmp')
    check(not tmp.exists() and not tmp.is_symlink(),'temporary path already exists')
    try:
        with tmp.open('xb') as f:f.write(patched);f.flush();os.fsync(f.fileno())
        with lp.open('xb') as f:f.write(raw);f.flush();os.fsync(f.fileno())
        # If finalization stops between lock and source pin, mismatch stays fail-closed.
        os.replace(tmp,common)
    finally:
        if tmp.exists():tmp.unlink()
    check(sha(lp)==h(raw) and h(raw).encode() in common.read_bytes(),'final lock mismatch')
    print('FINAL_RELEASE_LOCK_SHA256',h(raw))
    print('FINAL_COMMON_SHA256',sha(common))
if __name__=='__main__':main()
