#!/usr/bin/env python3
"""Read-only full raw replay and ext4 content-map audit. No file/image writes.
Usage: audit_ext4_data.py BASE FINAL BASE_TREE PAYLOAD_LOCK DELTA
For this audited ext4 format, directories/metadata/xattrs require audit_ext4_ea.py too.
"""
import argparse, hashlib, json, pathlib, re, struct, subprocess
def main():
 a=argparse.ArgumentParser(description=__doc__)
 for field in ('base','final','base_tree','payload_lock','delta'):a.add_argument(field,type=pathlib.Path)
 v=a.parse_args();rows=json.loads(v.payload_lock.read_text());changed={r['path'] for r in rows}
 names=sorted('/'+str(p.relative_to(v.base_tree)) for p in v.base_tree.rglob('*'))
 assert len(rows)==len(changed) and changed<=set(names)
 assert all(not re.search(r'\s|["\\]',p) for p in names)
 sha=lambda b:hashlib.sha256(b).hexdigest()
 def run(img,cmd,verb):
  q=subprocess.run(['debugfs','-f','/dev/stdin',str(img)],input=cmd.encode(),capture_output=True,check=True)
  assert not re.search(r'(File not found|not found by|Usage:|Command not found|Invalid argument)',q.stderr.decode(errors='replace'),re.I)
  return dict(b.split('\n',1) for b in q.stdout.decode(errors='replace').split('debugfs: '+verb+' ')[1:])
 for row in rows:
  for img,key in ((v.base,'expected_old'),(v.final,'sha256')):
   out=subprocess.check_output(['debugfs','-R','cat '+row['path'],str(img)],stderr=subprocess.DEVNULL)
   assert sha(out)==row[key],(row['path'],key)
 d=v.delta.read_bytes();size=v.base.stat().st_size;assert size==v.final.stat().st_size and size%4096==0 and len(d)%4100==0
 mods={};last=-1
 for i in range(0,len(d),4100):
  off=struct.unpack_from('<I',d,i)[0]
  assert last<off and off%4096==0 and off+4096<=size
  last=off;mods[off]=d[i+4:i+4100]
 oldh,newh=hashlib.sha256(),hashlib.sha256()
 with v.base.open('rb') as a,v.final.open('rb') as b:
  for off in range(0,size,4096):
   x=a.read(4096);y=b.read(4096)
   assert len(x)==len(y)==4096 and (x!=y)==(off in mods) and mods.get(off,x)==y,off
   oldh.update(x);newh.update(y)
  assert not a.read(1) and not b.read(1)
 c=''.join('stat '+p+'\n' for p in names);A,B=run(v.base,c,'stat'),run(v.final,c,'stat')
 assert set(A)==set(B)==set(names)
 reg=[];sym=0
 for p in names:
  if p in changed:continue
  av,bv=A[p],B[p];t=re.search(r'Type:\s*(.*?)\s+Mode:',av)[1]
  if t=='directory':continue
  if t=='symlink':
   m=re.search(r'^Fast link dest: (.+)$',av,re.M);n=re.search(r'^Fast link dest: (.+)$',bv,re.M)
   assert m and n and m[1]==n[1],p;sym+=1;continue
  # This pinned filesystem uses non-inline extent-backed regular files, and only fast symlinks.
  assert t=='regular' and all(not(int(re.search(r'Flags: (0x[0-9a-fA-F]+)',s)[1],16)&0x10000000) for s in (av,bv)),p
  reg.append(p)
 c=''.join('blocks '+p+'\n' for p in reg);X,Y=run(v.base,c,'blocks'),run(v.final,c,'blocks')
 assert set(X)==set(Y)==set(reg) and X==Y
 changedblocks={off//4096 for off in mods};total=0
 for p in reg:
  blocks=list(map(int,X[p].split()));total+=len(blocks)
  assert not set(blocks)&changedblocks,p
 print(json.dumps({'image_size_bytes':size,'base_sha256':oldh.hexdigest(),'final_sha256':newh.hexdigest(),'delta_sha256':sha(d),'exact_changed_blocks_replayed':len(mods),'changed_payload_hashes_verified':len(rows),'unchanged_regular_file_block_maps_verified':len(reg),'unchanged_regular_file_blocks_checked':total,'unchanged_regular_file_blocks_overlapped_by_delta':0,'unchanged_fast_symlinks_exact':sym},indent=2))
if __name__=='__main__':main()

