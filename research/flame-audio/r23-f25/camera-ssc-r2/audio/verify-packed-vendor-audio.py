#!/usr/bin/env python3
"""Read 13 immutable audio inputs/labels directly from vendor ext4; no mounts or writes."""
import argparse,hashlib,os,subprocess,re
from pathlib import Path
ap=argparse.ArgumentParser();ap.add_argument('root',type=Path);ap.add_argument('candidate',type=Path);a=ap.parse_args()
gold=a.root/'vendor-work/vendor_Flame_R23-F15.img';env=dict(os.environ,LD_LIBRARY_PATH=str(a.root/'deps/usr/lib/x86_64-linux-gnu'));exe=str(a.root/'deps/usr/sbin/debugfs')
def q(f,cmd):
 r=subprocess.run([exe,'-R',cmd,str(f)],env=env,capture_output=True)
 if r.returncode or r.stderr.decode().splitlines()[1:] or not r.stdout.strip():raise ValueError(str(f)+':'+cmd+':'+str(r.stderr))
 return r.stdout
files='bin/flame_audio_persist_check etc/init/init.flame-audio-persist.rc etc/init/flame_memfd.rc etc/init/android.hardware.audio.service.rc lib/hw/audio.primary.msmnile.so lib64/hw/audio.primary.msmnile.so lib/libflamecirrusspkrprot.so lib/libcirrusspkrprot.so lib64/libcirrusspkrprot.so etc/audio_platform_info_flame_native.xml etc/mixer_paths_flame_native.xml etc/audio_policy_configuration.xml etc/audio_policy_volumes.xml'.split()
def record(f,p):
 name='/'+p; data=q(f,'cat '+name); st=q(f,'stat '+name).decode();m=re.search(r'Type:\s+(\S+)\s+Mode:\s+(\d+)',st);n=re.search(r'User:\s+(\d+)\s+Group:\s+(\d+)',st);assert m and n
 se=q(f,'ea_list '+name).decode();assert 'security.selinux' in se
 # ea_get -x returns exact bytes even when embedded NUL suppresses the list display.
 attr=q(f,'ea_get -x '+name+' security.selinux');assert b'security.selinux' in attr
 return hashlib.sha256(data).hexdigest(),m.groups()+n.groups(),attr
with gold.open('rb') as stream:assert hashlib.file_digest(stream,'sha256').hexdigest()=='a592ec9f59cf13412f067faaa1d200abd5b2f0312812b7ba4ed280e54d26c66d'
for p in files:
 x=record(gold,p);y=record(a.candidate,p)
 if x!=y:raise SystemExit('BLOCK: content or ext4 credentials/SELinux drift: '+p)
 print('PASS',p,x[0])
print('raw ext4 immutable protected-audio file, owner, mode and label agreement:',len(files))
