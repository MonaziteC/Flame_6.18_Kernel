#!/usr/bin/env python3
"""Reproduce exact reviewed touched-file overlay without modifying its input checkout."""
import argparse, hashlib, json, os, shutil, subprocess, tempfile
from pathlib import Path
HERE=Path(__file__).resolve().parent
def require(ok, text):
    if not ok:raise RuntimeError(text)
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def safe(base,path): 
    p=Path(path)
    require(not p.is_absolute() and p.parts and '..' not in p.parts,'unsafe path')
    q=base/p
    require(q.resolve().is_relative_to(base.resolve()), 'path escape: '+path)
    return q
def snapshot(root):
    return {str(p.relative_to(root)):sha(p) for p in sorted(root.rglob('*')) if p.is_file()}
def replay(base,repo,out,lock):
    require(out.parent.is_dir() and not out.exists() and not out.is_symlink(),'fresh output required')
    for p,v in lock['checkpoints']['F25'].items():
        old=safe(base,p)
        require(old.is_file() and not old.is_symlink() and sha(old)==v,'incorrect F25 input '+p)
    for row in lock['patches']:
        p=safe(repo,row['path'])
        require(p.is_file() and not p.is_symlink() and sha(p)==row['sha256'],'unreviewed patch '+row['path'])
    with tempfile.TemporaryDirectory(dir=out.parent,prefix='.overlay-') as tmp:
        stage=Path(tmp)/'tree';stage.mkdir()
        for p in lock['checkpoints']['F25']:
            new=safe(stage,p);new.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(safe(base,p),new)
        for row in lock['patches']:
            p=safe(repo,row['path'])
            for check in (True,False):
                args=['patch','-d',str(stage),'-p1','--fuzz=0','--batch','--no-backup-if-mismatch','--input',str(p)]
                if check:args.append('--dry-run')
                subprocess.run(args,check=True)
            if row.get('checkpoint'):
                n=row['checkpoint'];require(snapshot(stage)==lock['checkpoints'][n],'source checkpoint diverged '+n)
                print('CHECKPOINT',n,flush=True)
        require(snapshot(stage)==lock['checkpoints']['R12'],'final source mismatch')
        require(not out.exists() and not out.is_symlink(),'destination became occupied')
        os.rename(stage,out)
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('f25_source',type=Path);p.add_argument('flame_repo',type=Path);p.add_argument('new_output',type=Path)
    a=p.parse_args();replay(a.f25_source.resolve(),a.flame_repo.resolve(),a.new_output.resolve(),json.loads((HERE/'source-lock.json').read_text()))
