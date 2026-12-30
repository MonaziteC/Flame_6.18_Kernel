#!/usr/bin/env python3
"""Compare existing host policy database reference and fully strict candidate.
No compile/load. Reports only stable types/classes and AV booleans.
"""
import subprocess,sys
query,base,new=sys.argv[1:]
checks=[]
for p in ['use_memfd_prop','default_prop','system_prop','exported_system_prop']:
    checks.append(('vendor_init',p,'property_service','set'))
    checks.extend(('vendor_init',p,'file',x) for x in ('read','getattr','map','open'))
for d in ['shell','sensors','hal_sensors_default','chre','hal_contexthub_default','system_server','untrusted_app','platform_app','priv_app','isolated_app','untrusted_app_25','untrusted_app_27','hal_camera_default','surfaceflinger','audioserver','hal_audio_default','mediacodec']:
    checks.extend((d,'ashmem_libcutils_device','chr_file',x) for x in ('open','read','write','getattr','map','ioctl'))
    checks.append((d,'ashmem_device','chr_file','open'))
text=''.join(' '.join(x)+'\n' for x in checks)
def get(policy):
    r=subprocess.run([query,policy,'/dev/stdin'],input=text,text=True,capture_output=True,check=True)
    v={}
    for l in r.stdout.splitlines():
        if l.startswith('libsepol.'):continue
        s,*t=l.split();assert s in ('YES','NO');v[tuple(t)]=s
    assert len(v)==len(checks),(len(v),len(checks));return v
b,n=get(base),get(new)
changed={k for k in checks if b[k]!=n[k]}
expected={('vendor_init','use_memfd_prop','property_service','set'),('vendor_init','default_prop','property_service','set')}|{('vendor_init','default_prop','file',x) for x in ('read','getattr','map','open')}
assert changed==expected and all(b[k]=='YES' and n[k]=='NO' for k in changed)
assert all(n[k]=='YES' for k in checks if k[1]=='ashmem_libcutils_device')
assert all(n[k]=='NO' for k in checks if k[1]=='ashmem_device' and k[0] not in ('untrusted_app_25','untrusted_app_27'))
print('checked',len(checks),'changed',len(changed),'strict contraction only')
for k in checks:
    if k[0]=='vendor_init' or (k[2]=='chr_file' and k[3]=='open'):print(*k,b[k],n[k])
print('PASS: 17 domains ashmem UUID/raw permission matrix unchanged; specific system property permissions unchanged')
