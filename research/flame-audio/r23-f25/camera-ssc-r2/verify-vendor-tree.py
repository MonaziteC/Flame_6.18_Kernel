#!/usr/bin/env python3
"""Read-only full ext4 tree audit after debugfs extraction/stat/ea_get batches."""
import argparse, hashlib,json,os,re,stat
from pathlib import Path
ap=argparse.ArgumentParser();ap.add_argument('--work',type=Path,required=True,help='F15 vendor-work directory');ap.add_argument('--final',type=Path,required=True,help='actual final extraction and debugfs metadata batches');ap.add_argument('--manifest',type=Path,required=True);args=ap.parse_args()
w=args.work;d=args.final;m=json.loads(args.manifest.read_text());a=set(m['added']);c=set(m['changed']);assert not m['removed']
def digest(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def inventory(root):
 out={}
 for dp,ds,fs in os.walk(root,followlinks=False):
  for n in ds+fs:
   p=Path(dp)/n;k=str(p.relative_to(root));st=p.lstat();mode=st.st_mode
   if stat.S_ISLNK(mode):out[k]=('symlink',os.readlink(p))
   elif stat.S_ISDIR(mode):out[k]=('dir',)
   elif stat.S_ISREG(mode):out[k]=('file',st.st_size,digest(p))
   else:raise RuntimeError(k)
 return out
base=inventory(w/'f15-tree');final=inventory(d/'tree');assert set(final)-set(base)==a,(set(final)-set(base),a);assert not set(base)-set(final)
changed={x for x in base if base[x]!=final[x]};assert changed==c,(sorted(changed-c),sorted(c-changed))
for path,h in m['reviewed_payload_sha256'].items():assert final[path][2]==h,path
# Stat output from the same original path list. Inodes, type, mode, flags, uid/gid/project unchanged for non-overlay paths.
def stats(p):
 out={}
 for block in p.read_text().split('debugfs: stat ')[1:]:
  path,body=block.split('\n',1);k=path.lstrip('/')
  i=re.search(r'Inode:\s*(\d+)\s+Type:\s*(.*?)\s+Mode:\s*([0-7]+)\s+Flags:\s*(0x[0-9a-fA-F]+)',body);u=re.search(r'User:\s*(\d+)\s+Group:\s*(\d+)\s+Project:\s*(\d+)',body)
  assert i and u,(k,body[:200]);out[k]=i.groups()+u.groups()
 return out
bs=stats(d/'base-stat.out');fs=stats(d/'final-stat.out');assert set(bs)==set(fs)==set(base)
for k in base:
 if k not in c:assert bs[k]==fs[k],(k,bs[k],fs[k])
 else:assert bs[k][1:]==fs[k][1:],(k,bs[k],fs[k])
# For all original xattrs included in the original metadata batch (3267), compare unchanged literal bytes, including changed file context.
ea={p.name for p in (w/'original-ea').iterdir() if p.is_file()};new={p.name for p in (d/'ea').iterdir() if p.is_file()};assert ea==new
for n in ea:assert (w/'original-ea'/n).read_bytes()==(d/'ea'/n).read_bytes(),n
out={'original_paths':len(base),'candidate_paths':len(final),'added':len(a),'changed':len(c),'removed':0,'unchanged_content':len(base)-len(c),'original_metadata_comparisons':len(bs),'literal_original_xattrs_equal':len(ea),'manifest_payloads_equal':len(m['reviewed_payload_sha256'])}
(d/'VENDOR-FULL-AUDIT.json').write_text(json.dumps(out,indent=2)+'\n');print(json.dumps(out,indent=2))
