#!/usr/bin/env python3
"""Apply reviewed explicit overlay to F15. Does not mount or flash a device.
Manifest is an array of {path, source, metadata: 'base'|'donor', sha256},
with source an absolute local reviewed file/dir path; metadata copied from
one pinned ext4 image. Reject missing/mismatched files and unlisted changes.
"""
import argparse, hashlib, json, os, re, shutil, subprocess, tempfile
from pathlib import Path, PurePosixPath
ap=argparse.ArgumentParser();ap.add_argument('--base',type=Path,required=True);ap.add_argument('--donor',type=Path,required=True);ap.add_argument('--manifest',type=Path,required=True);ap.add_argument('--dest',type=Path,required=True);a=ap.parse_args()
sha=lambda p:hashlib.file_digest(p.open('rb'),'sha256').hexdigest()
expected={'base':'a592ec9f59cf13412f067faaa1d200abd5b2f0312812b7ba4ed280e54d26c66d','donor':'954759aa95818bdb95fa63c55ac12c8c087da9d85028816fa867d8eb1d06339e'}
imgs={'base':a.base,'donor':a.donor}
for k,p in imgs.items():assert p.is_file() and sha(p)==expected[k],(k,p)
assert not a.dest.exists() and a.dest.parent.is_dir()
def run(img,cmd,write=False):
  argv=['debugfs']+(['-w'] if write else [])+['-R',cmd,str(img)]
  r=subprocess.run(argv,text=True,capture_output=True,check=True)
  if re.search(r'File not found|Command not found|Could not|not supported|No space|while (?:opening|writing|creating)|Invalid argument|already exists',r.stdout+r.stderr,re.I):raise RuntimeError((cmd,r.stdout,r.stderr))
  return r.stdout
manifest=json.loads(a.manifest.read_text())
if isinstance(manifest,dict):
  assert manifest['base_sha256']==expected['base'] and manifest['donor_sha256']==expected['donor'] and manifest['removed']==[]
  entries=manifest['entries'];assert set(manifest['added'])|set(manifest['changed'])=={e['path'] for e in entries}
  for e in entries:
    assert e['metadata_image'] in ('vendor-r2.img','vendor_Flame_R23-F15.img')
    e['metadata']='donor' if e['metadata_image']=='vendor-r2.img' else 'base'
    assert (e['op']=='add')==(e['metadata']=='donor')
else:entries=manifest
assert isinstance(entries,list) and entries
seen=set()
for e in entries:
  path=e['path'];pp=PurePosixPath(path);assert not pp.is_absolute() and '..' not in pp.parts and str(pp)==path and path not in seen
  assert re.fullmatch(r'[A-Za-z0-9_./@+\-]+',path),path
  assert path not in ('bin/flame_audio_persist_check','etc/init/flame_memfd.rc','etc/init/init.flame-audio-persist.rc')
  seen.add(path);p=Path(e['source']);assert p.is_file() or p.is_dir();assert not p.is_symlink()
  if p.is_file():assert sha(p)==e['sha256'],path
  else:assert e['sha256'] is None,path
  assert e['metadata'] in imgs
shutil.copyfile(a.base,a.dest)
with tempfile.TemporaryDirectory(prefix='flame-r2-meta-') as td:
  tmp=Path(td)
  for e in sorted(entries,key=lambda x:(not Path(x['source']).is_dir(),x['path'].count('/'),x['path'])):
    path='/'+e['path'];p=Path(e['source']);meta=imgs[e['metadata']];isdir=p.is_dir();
    st=run(meta,'stat '+path);mode=re.search(r'Mode:\s+([0-7]+)',st);ids=re.search(r'User:\s+(\d+)\s+Group:\s+(\d+)',st);assert mode and ids,(path,st)
    exists=e['metadata']=='base'
    if isdir:assert not exists;run(a.dest,'mkdir '+path,True)
    else:
      if exists:run(a.dest,'rm '+path,True)
      file=tmp/'payload';shutil.copyfile(p,file);run(a.dest,'write '+str(file)+' '+path,True)
    for key,val in [('uid',ids[1]),('gid',ids[2]),('mode',('04' if isdir else '010')+mode[1][-4:])]:run(a.dest,f'set_inode_field {path} {key} {val}',True)
    attrs=run(meta,'ea_list '+path);names=re.findall(r'^\s+([\w.]+)\s+\(\d+\)',attrs,re.M);assert 'security.selinux' in names,(path,attrs)
    for nm in names:
      x=tmp/'ea';y=tmp/'chk';x.unlink(missing_ok=True);y.unlink(missing_ok=True);run(meta,f'ea_get -f {x} {path} {nm}');run(a.dest,f'ea_set -f {x} {path} {nm}',True);run(a.dest,f'ea_get -f {y} {path} {nm}');assert x.read_bytes()==y.read_bytes(),(path,nm)
    check=run(a.dest,'stat '+path);assert re.search(r'User:\s+'+ids[1]+r'\s+Group:\s+'+ids[2]+r'\b',check);assert re.search(r'Mode:\s+'+mode[1]+r'\b',check)
    if not isdir:
      q=tmp/'readback';q.unlink(missing_ok=True);run(a.dest,f'dump {path} {q}');assert sha(q)==e['sha256'],path
    print('verified',path,flush=True)
print('RAW_SHA256',sha(a.dest))
