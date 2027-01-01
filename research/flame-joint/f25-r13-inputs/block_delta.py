#!/usr/bin/env python3
"""Create reversible direct R11 -> reviewed raw candidate deltas offline, without mounting any image."""
import argparse, hashlib, json, re, struct, tempfile
from pathlib import Path
from recover_inputs import R11,SIZE,publish_dir

BLOCK=4096
RECORD=BLOCK+4
def req(v,why):
    if not v: raise ValueError(why)
def digest(fp):
    return hashlib.file_digest(fp,'sha256').hexdigest()
def records(fp,size):
    last=-1
    while True:
        b=fp.read(RECORD)
        if not b:return
        req(len(b)==RECORD,'truncated delta record')
        off,=struct.unpack_from('<I',b)
        req(off%4096==0 and last<off<=size-BLOCK,'unaligned, duplicate, unsorted or out-of-range delta')
        yield off,b[4:]; last=off
def rehash(source,delta,size):
    h=hashlib.sha256(); it=records(delta,size); current=next(it,None)
    for off in range(0,size,BLOCK):
        b=source.read(BLOCK); req(len(b)==BLOCK,'truncated raw')
        if current is not None and current[0]==off:
            b=current[1];current=next(it,None)
        h.update(b)
    req(current is None and not source.read(1),'trailing raw or delta')
    return h.hexdigest()

def emit(base,new,size,want_base,want_new,work):
    req(size>0 and size%4096==0 and size<=2**32,'unsupported image geometry')
    req(bool(re.fullmatch('[0-9a-f]{64}',want_base)) and bool(re.fullmatch('[0-9a-f]{64}',want_new)) and want_base!=want_new,'need two different trusted raw pins')
    f=work/'forward.delta.bin';r=work/'inverse.delta.bin'
    sh=hashlib.sha256(); th=hashlib.sha256(); count=0
    with f.open('xb') as forward,r.open('xb') as inverse:
        for off in range(0,size,BLOCK):
            before,after=base.read(BLOCK),new.read(BLOCK)
            req(len(before)==BLOCK and len(after)==BLOCK,'raw size mismatch')
            sh.update(before);th.update(after)
            if before==after: continue
            h=struct.pack('<I',off);forward.write(h+after);inverse.write(h+before);count+=1
        req(not base.read(1) and not new.read(1),'raw longer than pinned')
    req(sh.hexdigest()==want_base and th.hexdigest()==want_new and count>0,'raw hash mismatch or unchanged')
    out={'bytes':size,'base_sha256':want_base,'target_sha256':want_new,'changed_blocks':count}
    for src,delta,wanted in ((base,f,want_new),(new,r,want_base)):
        src.seek(0)
        with delta.open('rb') as d:
            req(rehash(src,d,size)==wanted,'independent direct replay failed')
            d.seek(0);out[delta.name]={'bytes':delta.stat().st_size,'sha256':digest(d)}
    return out

def build(base,target,size,bsha,tsha,dest):
    req(not dest.exists() and not dest.is_symlink() and dest.parent.is_dir(),'new destination required')
    req(base.is_file() and target.is_file() and not base.samefile(target),'two distinct images required')
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        stage=Path(tmp)/'stage';stage.mkdir()
        with base.open('rb') as b,target.open('rb') as t:
            report=emit(b,t,size,bsha,tsha,stage)
        report.update({'schema':1,'transport':'raw byte offset uint32le + 4096 bytes; no headers','scope':'offline transport only; no boot, ABI, camera, C2 or Airbrush acceptance'})
        (stage/'replay.json').write_text(json.dumps(report,sort_keys=True,indent=2)+'\n')
        req(not dest.exists() and not dest.is_symlink(),'destination changed'); publish_dir(stage,dest)
    return report
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('original_r11',type=Path);p.add_argument('candidate_raw',type=Path);p.add_argument('reviewed_candidate_sha256');p.add_argument('new_output_dir',type=Path)
    a=p.parse_args();print(json.dumps(build(a.original_r11,a.candidate_raw,SIZE,R11,a.reviewed_candidate_sha256,a.new_output_dir),sort_keys=True))
