#!/usr/bin/env python3
"""Read-only ext4 metadata and actual extended-attribute audit; no mounting.
Usage: python3 audit_ext4_ea.py BASE FINAL BASE_TREE PAYLOAD_LOCK
BASE_TREE must be independently rdumped from BASE. Filesystem paths come from it;
the on-disk directory inventories of both images are checked separately.
Debugfs (e2fsprogs >= 1.47), Python 3.9+; does not need root or write access.
"""
import sys, argparse, json, pathlib, subprocess, re, collections
def main():
 ap=argparse.ArgumentParser(description=__doc__)
 for k in ('base','final','base_tree','payload_lock'):ap.add_argument(k,type=pathlib.Path)
 args=ap.parse_args()
 rows=json.loads(args.payload_lock.read_text());changed={r['path'] for r in rows}
 # Only ship a parameterised tool, never a private path inventory or label values.
 names=sorted('/'+str(p.relative_to(args.base_tree)) for p in args.base_tree.rglob('*'))
 assert all(not re.search(r'\s|["\\]',p) for p in names)
 assert len(changed)==len(rows) and changed<=set(names)
 dirs=['/']+sorted('/'+str(p.relative_to(args.base_tree)) for p in args.base_tree.rglob('*') if p.is_dir() and not p.is_symlink())
 def debug(img,cmd):
  r=subprocess.run(['debugfs','-f','/dev/stdin',str(img)],input=cmd.encode(),capture_output=True,check=True)
  err=r.stderr.decode(errors='replace')
  assert not re.search(r'(File not found|not found by|Usage:|Command not found|Invalid argument|while opening)',err,re.I), err[:400]
  return r.stdout.decode(errors='replace')
 def split(o,verb):
  r={}
  for b in o.split('debugfs: '+verb+' ')[1:]:
   k,v=b.split('\n',1);assert k not in r,k;r[k]=v
  return r
 def statrow(s):
  i=re.search(r'Inode:\s*(\d+)\s+Type:\s*(.*?)\s+Mode:\s*([0-7]+)\s+Flags:\s*(0x[\da-fA-F]+)',s)
  u=re.search(r'User:\s*(\d+)\s+Group:\s*(\d+)\s+Project:\s*(\d+)\s+Size:\s*(\d+)',s)
  assert i and u
  attrs=tuple(sorted(re.findall(r'^\s+([\w.]+) \((\d+)\)',s,re.M)))
  assert len({k for k,_ in attrs})==len(attrs)
  return i.groups()+u.groups()+(attrs,)
 def metadata(img):
  x=split(debug(img,''.join('stat '+p+'\n' for p in names)),'stat')
  assert set(x)==set(names)
  return {p:statrow(s) for p,s in x.items()}
 a,b=metadata(args.base),metadata(args.final)
 for p in names:
  if p in changed:
   # Inode number and file size may change on an explicitly replaced file.
   assert a[p][1:7]==b[p][1:7] and a[p][-1]==b[p][-1],p
  else:
   assert a[p]==b[p],p
 cmds=''.join('ea_get -x '+p+' '+k+'\n' for p,meta in a.items() for k,_ in meta[-1])
 def values(img):
  x=split(debug(img,cmds),'ea_get')
  count=0
  for p,meta in a.items():
   for k,length in meta[-1]:
    name='-x '+p+' '+k
    # Require a parsed exact byte count, not just matching stat names or an empty result.
    v=re.fullmatch(re.escape(k)+r' \((\d+)\) = ?((?:[\da-fA-F]{2}\s*)*)',x[name].strip())
    assert v and int(length)==int(v.group(1))==len(bytes.fromhex(v.group(2))),name
    x[name]=bytes.fromhex(v.group(2));count+=1
  assert count==len(x)
  return x
 m,n=values(args.base),values(args.final)
 assert set(m)==set(n) and m==n
 def listing(img):
  return split(debug(img,''.join('ls -p '+p+'\n' for p in dirs)),'ls -p')
 def entries(block):
  r={}
  for line in block.strip().splitlines():
   _,ino,mode,uid,gid,name,size,_=line.split('/')
   if name not in ('.','..') and ino!='0':
    assert name not in r,name
    r[name]=(ino,mode,uid,gid,size)
  return r
 x,y=listing(args.base),listing(args.final)
 assert set(x)==set(y)==set(dirs)
 actual=set()
 for k in x:
  p,q=entries(x[k]),entries(y[k]);assert set(p)==set(q),k
  for name,entry in p.items():
   f=k.rstrip('/')+'/'+name;actual.add(f)
   if f in changed:
    assert entry[1:4]==q[name][1:4],f
   else:
    assert entry==q[name],f
 assert actual==set(names)
 print(json.dumps({'paths':len(names),'directories':len(dirs),'allowed_changed_paths':len(changed),'metadata_records_verified':len(names),'actual_xattr_byte_values_verified':len(m),'xattr_type_counts':dict(collections.Counter(k for meta in a.values() for k,_ in meta[-1])),'no_added_removed_paths':True,'xattrs_exact':True},indent=2))
if __name__=='__main__':main()

