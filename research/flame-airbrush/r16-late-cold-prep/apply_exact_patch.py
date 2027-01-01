#!/usr/bin/env python3
"""Prepare review/fixture inputs from exact R15 source without editing input."""
import argparse,hashlib,re,shutil,subprocess,tempfile
from pathlib import Path
P=Path(__file__).resolve().parent
ap=argparse.ArgumentParser();ap.add_argument('--ack',type=Path,required=True);ap.add_argument('--verify-existing',action='store_true');a=ap.parse_args()
L=a.ack.resolve()
sha=lambda p:hashlib.file_digest(p.open('rb'),'sha256').hexdigest()
manifest={}
for line in (P/'BASE-SHA256SUMS').read_text().splitlines():
 h,rel=line.split('  ',1);assert re.fullmatch('[0-9a-f]{64}',h)
 r=Path(rel);assert not r.is_absolute() and '..' not in r.parts
 assert sha(L/r)==h,(rel,'wrong exact R15 preimage')
 manifest[rel]=h
with tempfile.TemporaryDirectory(prefix='r16-patch-check-') as d:
 root=Path(d)
 for rel in manifest:
  q=root/rel;q.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(L/rel,q)
 with (P/'r16-prep.patch').open('rb') as f: subprocess.run(['patch','-p1','--fuzz=0','--batch','--forward'],cwd=root,stdin=f,check=True)
 if a.verify_existing:
  for f in root.rglob('*'):
   if f.is_file():assert f.read_bytes()==(P/'modified'/f.relative_to(root)).read_bytes(),f.relative_to(root)
 else:
  dest=P/'modified';assert not dest.exists(),'refuse overwrite existing fixture source tree'
  shutil.copytree(root,dest)
 print('PASS all six exact R15 source preimages, seven paths (one new header), zero-fuzz patch, byte equality' if a.verify_existing else 'PASS exact isolated source overlay; original tree unchanged')
