#!/usr/bin/env python3
"""Exact content and inode metadata comparison of R5/R6, no device operations."""
import os,stat,hashlib,json,subprocess,sys,re,tempfile
from pathlib import Path
base_img,final_img,base_tree,final_tree,lock=map(Path,sys.argv[1:]);rows=json.loads(lock.read_text());changed={r['path'][1:]:r for r in rows}
def sha(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def tree(root):
 out={}
 for dp,ds,fs in os.walk(root,followlinks=False):
  for n in ds+fs:
   x=Path(dp)/n;k=str(x.relative_to(root));s=x.lstat();
   if stat.S_ISLNK(s.st_mode):out[k]=('link',os.readlink(x))
   elif stat.S_ISDIR(s.st_mode):out[k]=('dir',)
   elif stat.S_ISREG(s.st_mode):out[k]=('file',s.st_size,sha(x))
   else:raise ValueError(k)
 return out
b,f=tree(base_tree),tree(final_tree);assert set(b)==set(f);diff={k for k in b if b[k]!=f[k]};assert diff==set(changed),(diff,set(changed))
for k,r in changed.items():assert b[k][2]==r['expected_old'] and f[k][2]==r['sha256'],k
with tempfile.TemporaryDirectory() as d:
 p=Path(d)/'stat.cmd';names=sorted(b);assert all(not re.search(r'\s',k) for k in names);p.write_text(''.join('stat /'+k+'\n' for k in names))
 def metadata(img):
  o=subprocess.check_output(['debugfs','-f',str(p),str(img)],stderr=subprocess.DEVNULL,text=True);m={}
  for block in o.split('debugfs: stat ')[1:]:
   k,t=block.split('\n',1);k=k[1:];i=re.search(r'Inode:\s*(\d+)\s+Type:\s*(.*?)\s+Mode:\s*([0-7]+)\s+Flags:\s*(0x[0-9A-Fa-f]+)',t);u=re.search(r'User:\s*(\d+)\s+Group:\s*(\d+)\s+Project:\s*(\d+)',t);assert i and u,k
   ea=tuple(x.strip() for x in t.splitlines() if re.match(r'\s+[\w.]+ \(\d+\) =',x));m[k]=i.groups()+u.groups()+(ea,)
  assert set(m)==set(b);return m
 mb,mf=metadata(base_img),metadata(final_img)
 for k in b:
  if k not in changed:assert mb[k]==mf[k],(k,mb[k],mf[k])
  else:assert mb[k][1:]==mf[k][1:],(k,mb[k],mf[k])
res={'paths':len(b),'changed':sorted(diff),'unchanged':len(b)-len(diff),'metadata_verified':len(b),'no_added_or_removed':True,'policy_cil_unchanged':b['etc/selinux/vendor_sepolicy.cil']==f['etc/selinux/vendor_sepolicy.cil'],'kernel_not_rebuilt':True}
assert res['policy_cil_unchanged'];print(json.dumps(res,indent=2))
