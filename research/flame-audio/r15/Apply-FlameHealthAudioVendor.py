#!/usr/bin/env python3
"""Windows/Linux standard-library offline copy with exact reviewed block delta.
Never mounts/flashes or writes the input; verify final image before returning.
"""
import argparse
import hashlib
import json
from pathlib import Path
from zipfile import ZipFile, is_zipfile
from contextlib import ExitStack
import os
PLAN_SHA='ff383c72c617623aeb46c2ee350e2bff2586c411a8e56b844df90e662594a6ab'
SIZE=941215744
BUF=8*1024*1024
def sha(path):
 h=hashlib.sha256()
 with path.open('rb') as f:
  while b:=f.read(BUF):h.update(b)
 return h.hexdigest()
def verify_and_copy(source, target):
 source=source.resolve(strict=True);target=target.resolve()
 if source==target or target.exists():raise ValueError('Output already exists or equals input; no overwrite')
 plan_path=Path(__file__).with_name('Flame-R15-Health-Audio-Delta.json')
 if sha(plan_path)!=PLAN_SHA:raise ValueError('Plan SHA mismatch')
 j=json.loads(plan_path.read_text(encoding='utf-8'))
 if j['base_size']!=SIZE or j['candidate_raw_size']!=SIZE or len(j['hunks'])!=2:raise ValueError('Plan size/format')
 hunks=sorted([(h['offset'],bytes.fromhex(h['old']),bytes.fromhex(h['new'])) for h in j['hunks']])
 for i,(off,old,new) in enumerate(hunks):
  if off<0 or not len(new) or len(old)!=len(new) or off+len(new)>SIZE or (i and off<hunks[i-1][0]+len(hunks[i-1][1])):raise ValueError('Plan ranges')
 zipped=is_zipfile(source)
 if sha(source)!=(j['source_zip_sha256'] if zipped else j['base_sha256']):raise ValueError('Input is not exact verified original')
 created=False
 try:
  with ExitStack() as stack:
   if zipped:
    z=stack.enter_context(ZipFile(source));items=z.infolist()
    if len(items)!=1 or items[0].filename!='vendor_618_v29r5.img' or items[0].file_size!=SIZE:raise ValueError('Original ZIP shape')
    inp=stack.enter_context(z.open(items[0]))
   else:inp=stack.enter_context(source.open('rb'))
   out=stack.enter_context(target.open('xb'));created=True
   orig=hashlib.sha256();candidate=hashlib.sha256();pos=covered=changed=0
   while raw:=inp.read(BUF):
    orig.update(raw);buf=bytearray(raw);end=pos+len(buf)
    if end>SIZE:raise ValueError('Raw image size')
    for off,old,new in hunks:
     lo,hi=max(pos,off),min(end,off+len(old))
     if lo<hi:
      x,a,n=lo-pos,lo-off,hi-lo
      if buf[x:x+n]!=old[a:a+n]:raise ValueError('Original span mismatch')
      buf[x:x+n]=new[a:a+n];covered+=n;changed+=sum(p!=q for p,q in zip(old[a:a+n],new[a:a+n]))
    out.write(buf);candidate.update(buf);pos=end
   out.flush();os.fsync(out.fileno())
  if pos!=SIZE or covered!=sum(len(h[1]) for h in hunks) or changed!=j['changed_bytes'] or orig.hexdigest()!=j['base_sha256'] or candidate.hexdigest()!=j['candidate_raw_sha256'] or sha(target)!=j['candidate_raw_sha256']:raise ValueError('Final/streaming image verification failed')
  print('Verified new candidate:',target)
  print('SHA-256:',j['candidate_raw_sha256'])
  print('Source untouched; no device action performed.')
 except BaseException:
  if created:target.unlink(missing_ok=True)
  raise
if __name__=='__main__':
 a=argparse.ArgumentParser(description=__doc__)
 a.add_argument('source',type=Path)
 a.add_argument('output',type=Path,nargs='?',default=Path('vendor_618_v29r5_R15-health-audio.img'))
 v=a.parse_args()
 verify_and_copy(v.source,v.output)
