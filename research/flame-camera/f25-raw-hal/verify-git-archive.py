#!/usr/bin/env python3
"""Verify an immutable Gitiles tar archive by reconstructing its Git tree ID.
Gzip archive bytes can differ across servers. Git object bytes, modes and
ordered directory trees must match the independently pinned official tree.
No symlink is followed and no archive files are written by this verifier.
"""
from pathlib import Path,PurePosixPath
import hashlib,tarfile,sys

def obj(kind,b):return hashlib.sha1(f'{kind} {len(b)}\0'.encode()+b).digest()
def verify(file,expected):
    folders={():{}};files={}
    with tarfile.open(file) as a:
        for m in a:
            parts=PurePosixPath(m.name).parts
            if not parts:continue
            assert not PurePosixPath(m.name).is_absolute() and '..' not in parts
            for i in range(1,len(parts)):folders.setdefault(parts[:i],{})
            if m.isdir():folders.setdefault(parts,{});continue
            if m.isfile():mode='100755' if m.mode&0o111 else '100644';blob=a.extractfile(m).read()
            elif m.issym():mode='120000';blob=m.linkname.encode()
            else:raise ValueError(f'unsupported tar member type {m.name}')
            assert parts not in files
            files[parts]=(mode,obj('blob',blob))
    for parts,(mode,h) in files.items():folders[parts[:-1]][parts[-1]]=(mode,h)
    for parts in sorted(folders,key=len,reverse=True):
        vals=folders[parts]
        data=b''.join((mode+' '+name+'\0').encode()+h for name,(mode,h) in sorted(vals.items(),key=lambda v:v[0]+('/' if v[1][0]=='40000' else '')))
        h=obj('tree',data)
        if parts:folders[parts[:-1]][parts[-1]]=('40000',h)
    assert h.hex()==expected,(h.hex(),expected)
    print(file,'tree',h.hex(),'sha256',hashlib.file_digest(Path(file).open('rb'),'sha256').hexdigest(), 'verified')
if __name__=='__main__':
    if len(sys.argv)!=3:raise SystemExit('usage: verify-git-archive.py archive.tgz EXPECTED_GIT_TREE_ID')
    verify(sys.argv[1],sys.argv[2])
