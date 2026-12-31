#!/usr/bin/env python3
"""Offline R7 overlay on the exact proven R5 vendor. Never mount or flash.
JSON list entries: path (absolute ext4 path), source (local file), expected_old, sha256.
Only existing regular files in explicit R7 allowlist can be replaced. Metadata/xattrs
are copied from base and verified; all untouched inodes are independently audited.
"""
import argparse,hashlib,json,os,re,shutil,subprocess,tempfile
from pathlib import Path,PurePosixPath
BASE='0432b2bbf8d3fc7412b8575f97721a00062217d137ea9cb5dfe14ff5c43c35e0'
SIZE=941215744
ALLOWED={'/bin/flame_sscrpcd','/bin/flame_ssc_gate','/lib64/libflame_chre_sdsp.so','/etc/selinux/vendor_property_contexts','/lib64/libdrm.so','/lib64/libcamera.so','/lib64/hw/camera.msmnile.so'}
sha=lambda p:hashlib.file_digest(p.open('rb'),'sha256').hexdigest()
ap=argparse.ArgumentParser();ap.add_argument('--base',type=Path,required=True);ap.add_argument('--manifest',type=Path,required=True);ap.add_argument('--dest',type=Path,required=True);a=ap.parse_args()
assert a.base.stat().st_size==SIZE and sha(a.base)==BASE
assert not a.dest.exists() and a.dest.parent.is_dir()
rows=json.loads(a.manifest.read_text());assert rows and isinstance(rows,list) and len(rows)==len(ALLOWED) and {r['path'] for r in rows}==ALLOWED
def debug(img,cmd,write=False):
 r=subprocess.run(['debugfs']+(['-w'] if write else [])+['-R',cmd,str(img)],text=True,capture_output=True,check=True)
 if re.search(r'File not found|Command not found|Could not|not supported|No space|while (?:opening|writing|creating)|Invalid argument|already exists',r.stdout+r.stderr,re.I):raise RuntimeError((cmd,r.stdout,r.stderr))
 return r.stdout
def st(img,path):
 s=debug(img,'stat '+path);i=re.search(r'Inode:\s*(\d+)\s+Type:\s*(.*?)\s+Mode:\s*([0-7]+)\s+Flags:\s*(0x[0-9a-fA-F]+)',s);u=re.search(r'User:\s*(\d+)\s+Group:\s*(\d+)\s+Project:\s*(\d+)\s+Size:\s*(\d+)',s);assert i and u and i[2]=='regular',(path,s);return i.groups()+u.groups()
def attrs(img,path):
 s=debug(img,'ea_list '+path);names=re.findall(r'^\s+([\w.]+)\s+\(\d+\)',s,re.M);assert 'security.selinux' in names,path;return names
with tempfile.TemporaryDirectory(prefix='flame-r6-meta-') as w:
 w=Path(w);p=w/'payload';old=w/'old';new=w/'new'
 for row in rows:
  path=row['path'];assert path in ALLOWED and str(PurePosixPath(path))==path,path
  src=Path(row['source']);assert src.is_file() and not src.is_symlink() and sha(src)==row['sha256'],path
  old.unlink(missing_ok=True);debug(a.base,f'dump {path} {old}');assert sha(old)==row['expected_old'],path
  st(a.base,path);attrs(a.base,path)
 shutil.copyfile(a.base,a.dest);a.dest.chmod(0o600)
 for row in rows:
  path=row['path'];src=Path(row['source']);meta=st(a.base,path);names=attrs(a.base,path)
  # UID/GID, type, complete available xattrs, mode, inode flags/project. Do not alter other entries.
  assert meta[3]=='0x80000' and meta[6]=='0',(path,meta)
  debug(a.dest,'rm '+path,True);shutil.copyfile(src,p);debug(a.dest,f'write {p} {path}',True)
  for key,val in [('uid',meta[4]),('gid',meta[5]),('mode','010'+meta[2][-4:])]:debug(a.dest,f'set_inode_field {path} {key} {val}',True)
  for nm in names:
   x=w/'x';y=w/'y';x.unlink(missing_ok=True);y.unlink(missing_ok=True)
   debug(a.base,f'ea_get -f {x} {path} {nm}');debug(a.dest,f'ea_set -f {x} {path} {nm}',True);debug(a.dest,f'ea_get -f {y} {path} {nm}');assert x.read_bytes()==y.read_bytes(),(path,nm)
  fin=st(a.dest,path);assert fin[1:7]==meta[1:7],(path,meta,fin);assert set(attrs(a.dest,path))==set(names)
  new.unlink(missing_ok=True);debug(a.dest,f'dump {path} {new}');assert sha(new)==row['sha256'],path
  print('VERIFIED',path,fin[7],row['sha256'],flush=True)
assert a.dest.stat().st_size==SIZE
print('R7_RAW_SHA256',sha(a.dest))
