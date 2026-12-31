from pathlib import Path
import subprocess,os,re,json,shutil,hashlib,argparse
ap=argparse.ArgumentParser(description='Apply only reviewed camera/SSC payload changes to exact F15 vendor. Never flash.')
ap.add_argument('work',type=Path);ap.add_argument('--debugfs',default='debugfs');args=ap.parse_args()
w=args.work.resolve();base=w/'vendor_Flame_R23-F15.img';ref=w/'vendor-r2.img';out=w/'vendor_Flame_R23-F25-Camera-SSC-candidate.img';stage=w/'f25-overlay';assert not out.exists()
for p,h in [(base,'a592ec9f59cf13412f067faaa1d200abd5b2f0312812b7ba4ed280e54d26c66d'),(ref,'954759aa95818bdb95fa63c55ac12c8c087da9d85028816fa867d8eb1d06339e')]:
 assert hashlib.file_digest(p.open('rb'),'sha256').hexdigest()==h,p
stage.mkdir();env=dict(os.environ);dbg=args.debugfs
def run(img,cmd,write=False):
 a=[str(dbg)]+(['-w'] if write else [])+['-R',cmd,str(img)]
 r=subprocess.run(a,env=env,text=True,capture_output=True,check=True)
 if re.search(r'File not found|Command not found|Could not|not supported|No space|while (?:opening|writing|creating)|Invalid argument',r.stdout+r.stderr,re.I):raise RuntimeError((cmd,r.stdout,r.stderr))
 return r.stdout
diff=json.loads((w/'vendor-diff.json').read_text());assert not diff['removed']
keep={'bin/flame_audio_persist_check','etc/init/flame_memfd.rc'};custom={'etc/init/init.flame618.rc','etc/selinux/vendor_sepolicy.cil'}
replace=set(diff['changed'])-keep-custom;assert replace=={'etc/init/android.hardware.camera.provider@2.7-service-google.rc','etc/init/vendor.sensors.sscrpcd.rc','etc/selinux/vendor_file_contexts','etc/selinux/vendor_property_contexts','etc/ueventd.rc','etc/vintf/manifest/android.hardware.camera.provider@2.7-service-google.xml','lib64/hw/camera.msmnile.so'}
f=w/'f15-tree';n=w/'r2-tree'
init=(f/'etc/init/init.flame618.rc').read_text();line='    write /sys/class/remoteproc/remoteproc0/state start\n';assert init.count(line)==1
(stage/'init.flame618.rc').write_text(init.replace(line,'',1))
basecil=(f/'etc/selinux/vendor_sepolicy.cil').read_text();refcil=(n/'etc/selinux/vendor_sepolicy.cil').read_text()
for leaf,typ in [('name','vendor_flame_slpi_gate_name'),('state','vendor_flame_slpi_gate_state')]:
 old=f'(genfscon sysfs "/devices/platform/soc/5c00000.remoteproc/remoteproc/remoteproc0/{leaf}" (u object_r sysfs_ssr ((s0) (s0))))'
 new=old.replace('sysfs_ssr',typ);assert basecil.count(old)==1 and refcil.count(new)==1;basecil=basecil.replace(old,new,1)
marker='; Private helper with no block open/read/write, no mount, no RPC, no HAL changes.'
assert refcil.count(marker)==1 and marker not in basecil
(stage/'vendor_sepolicy.cil').write_text(basecil.rstrip()+'\n\n'+refcil[refcil.index(marker):])
# Context and uevent files must preserve the F15 base verbatim and append only.
for p in ['etc/selinux/vendor_file_contexts','etc/selinux/vendor_property_contexts','etc/ueventd.rc']:assert (n/p).read_bytes().startswith((f/p).read_bytes())
shutil.copyfile(base,out)
# Exact metadata and xattrs from the original reference for each intended entry.
def install(path,source,meta,added=False):
 path='/'+path; st=run(meta,'stat '+path); mode=re.search(r'Mode:\s+([0-7]+)',st);ids=re.search(r'User:\s+(\d+)\s+Group:\s+(\d+)',st);assert mode and ids
 isdir=source.is_dir();assert isdir or source.is_file()
 if isdir:assert added;run(out,'mkdir '+path,True)
 else:
  if not added:run(out,'rm '+path,True)
  run(out,'write '+str(source)+' '+path,True)
 for key,v in [('uid',ids[1]),('gid',ids[2]),('mode',('04' if isdir else '010')+mode[1][-4:])]:run(out,f'set_inode_field {path} {key} {v}',True)
 attrs=run(meta,'ea_list '+path);names=re.findall(r'^\s+([\w.]+)\s+\(\d+\)',attrs,re.M)
 assert 'security.selinux' in names,(path,attrs)
 for j,nm in enumerate(names):
  tmp=stage/'ea-temp';tmp.unlink(missing_ok=True);run(meta,f'ea_get -f {tmp} {path} {nm}')
  assert tmp.exists();run(out,f'ea_set -f {tmp} {path} {nm}',True)
  chk=stage/'ea-check';chk.unlink(missing_ok=True);run(out,f'ea_get -f {chk} {path} {nm}');assert chk.read_bytes()==tmp.read_bytes(),(path,nm)
 check=run(out,'stat '+path);assert re.search(r'User:\s+'+ids[1]+r'\s+Group:\s+'+ids[2]+r'\b',check)
 assert re.search(r'Mode:\s+'+mode[1]+r'\b',check),(path,mode[1],check)
 print('installed',path,flush=True)
# Added directories first by depth, then files; every new payload is verified historical r2.
for p in sorted(diff['added'],key=lambda p:(not (n/p).is_dir(),p.count('/'),p)):install(p,n/p,ref,True)
for p in sorted(replace):install(p,n/p,ref)
for p in sorted(custom):install(p,stage/Path(p).name,base)
print('Candidate assembled on byte-verified F15 original; audio and memfd original retained',flush=True)
