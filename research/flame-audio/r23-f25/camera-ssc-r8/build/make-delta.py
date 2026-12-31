#!/usr/bin/env python3
"""Generate and verify the exact <u32 byte offset, 4096-byte block> R7 delta."""
import argparse, hashlib, json, struct
from pathlib import Path
BASE='be1d41f0f6f2a670fd80a9003e4611934d1d8ce1ed8ea72dd0ae9f6dc9669b53'
SIZE=941215744
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def main():
    q=argparse.ArgumentParser()
    for name in ('base','target','delta'):q.add_argument(name,type=Path)
    a=q.parse_args()
    assert a.base.stat().st_size==a.target.stat().st_size==SIZE
    assert sha(a.base)==BASE and not a.delta.exists()
    n=0
    with a.base.open('rb') as f,a.target.open('rb') as g,a.delta.open('xb') as d:
        for off in range(0,SIZE,4096):
            s,t=f.read(4096),g.read(4096)
            if s!=t:d.write(struct.pack('<I',off)+t);n+=1
    raw=a.delta.read_bytes();replay=hashlib.sha256();j=0
    with a.base.open('rb') as f:
        for off in range(0,SIZE,4096):
            s=f.read(4096)
            if j<len(raw) and struct.unpack_from('<I',raw,j)[0]==off:
                s=raw[j+4:j+4100];j+=4100
            replay.update(s)
    assert j==len(raw)==n*4100 and replay.hexdigest()==sha(a.target)
    print(json.dumps(dict(records=n,bytes=len(raw),sha256=sha(a.delta),source=BASE,target=replay.hexdigest()),indent=2))
if __name__=='__main__':main()
