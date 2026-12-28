#!/usr/bin/env python3
"""Exact verified health-audio -> AOD *copy*; stdlib only, no device action."""
from pathlib import Path
import argparse, hashlib, json, os, struct
PLAN_SHA='a7a13bcc72f443e5b06f0f40049d1503d035993fe1047be35d3823a0274c47f9'
SIZE=941215744
BUF=8*1024*1024
def digest(p):
 h=hashlib.sha256()
 with p.open('rb') as f:
  while b:=f.read(BUF):h.update(b)
 return h.hexdigest()
def parse_plan():
 d=Path(__file__).parent
 plan=d/'Flame-R17-Native-Delta.json'; delta=d/'Flame-R17-Native-OnlyChanges.bin'
 if digest(plan)!=PLAN_SHA:raise ValueError('Unexpected plan SHA')
 j=json.loads(plan.read_text(encoding='utf-8'))
 b=delta.read_bytes()
 if len(b)!=j['patch_size'] or hashlib.sha256(b).hexdigest()!=j['patch_sha256']:raise ValueError('Unexpected delta SHA')
 magic,size,total,num=struct.unpack_from('<8sQQI',b)
 if magic!=b'FR17AUD1' or size!=SIZE or size!=j['base_size'] or total!=j['changed_bytes'] or num!=j['records']:raise ValueError('Invalid delta header')
 at=struct.calcsize('<8sQQI');rec=[];last=0;count=0
 for _ in range(num):
  if at+12>len(b):raise ValueError('Truncated delta')
  off,n=struct.unpack_from('<QI',b,at);at+=12
  if not 1<=n<=4096 or off<last or off+n>size or at+n>len(b):raise ValueError('Invalid or overlapping delta record')
  rec.append((off,b[at:at+n]));at+=n;last=off+n;count+=n
 if at!=len(b) or count!=total:raise ValueError('Invalid delta length')
 return j,rec
def apply_stream(src,dst,j,rec):
 a=hashlib.sha256();b=hashlib.sha256();pos=idx=covered=0
 while raw:=src.read(BUF):
  a.update(raw);out=bytearray(raw);end=pos+len(raw)
  if end>j['base_size']:raise ValueError('Unexpected raw size')
  while idx<len(rec) and rec[idx][0]<end:
   off,new=rec[idx];lo=max(pos,off);hi=min(end,off+len(new));i=lo-pos;k=lo-off;n=hi-lo
   if n<=0:raise ValueError('Patch traversal failed')
   # Delta includes exclusively changed bytes, not original vendor segments.
   if any(x==y for x,y in zip(out[i:i+n],new[k:k+n])):raise ValueError('Delta record has unchanged byte')
   out[i:i+n]=new[k:k+n];covered+=n
   if hi==off+len(new):idx+=1
   else:break
  dst.write(out);b.update(out);pos=end
 if pos!=j['base_size'] or idx!=len(rec) or covered!=j['changed_bytes'] or a.hexdigest()!=j['base_sha256'] or b.hexdigest()!=j['candidate_sha256']:raise ValueError('Complete stream verification failed')
 return b.hexdigest()
def main():
 p=argparse.ArgumentParser(description=__doc__)
 p.add_argument('source',type=Path)
 p.add_argument('output',type=Path,nargs='?',default=Path('vendor_618_v29r5_R17-native-audio-AOD.img'))
 v=p.parse_args();src=v.source.resolve(strict=True);dst=v.output.resolve()
 if src==dst or dst.exists():raise ValueError('Output must be a new file, not the input')
 j,rec=parse_plan()
 if src.stat().st_size!=j['base_size'] or digest(src)!=j['base_sha256']:raise ValueError('Input must be exact verified R15-health-audio-AOD.img')
 created=False
 try:
  with src.open('rb') as a,dst.open('xb') as b:
   created=True;sha=apply_stream(a,b,j,rec);b.flush();os.fsync(b.fileno())
  if digest(dst)!=sha:raise ValueError('Output readback SHA mismatch')
  print('Verified new R17 native audio vendor copy:',dst,'\nSHA-256:',sha,'\nSource unchanged; no flash performed.')
 except BaseException:
  if created:dst.unlink(missing_ok=True)
  raise
if __name__=='__main__':main()
