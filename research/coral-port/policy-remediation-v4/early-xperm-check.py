#!/usr/bin/env python3
"""Read-only existing xperm AVTAB helper queries. No policy load or mutation."""
import re,subprocess,sys
q,base,full=sys.argv[1:]
def xp(policy,d,t):
 r=subprocess.run([q,policy,d,t,'chr_file'],check=True,text=True,capture_output=True)
 lines=[l.strip() for l in r.stdout.splitlines() if l.strip() and not l.startswith('libsepol')]
 return lines
# The CHRE system heap existing ordinary xperms must be exactly unchanged.
a=xp(base,'chre','dmabuf_system_heap_device');b=xp(full,'chre','dmabuf_system_heap_device')
assert a==b,(a,b)
print('CHRE heap XPERM unchanged:',*b,sep='\n')
# The new dedicated device contains exactly the reviewed native sensors ioctl
# function bits under command-group 0x52, and no other allowx driver/group.
a=xp(full,'sensors','vendor_flame_sdsp_rpc_device')
assert len(a)==3,a
assert re.search(r'kind=0x1 driver=0x52$',a[0]),a
assert set(a[1].split())=={'03','08','0a','0b','0d'},a
assert 'xperm entries=1; conditional_rules=none' in a[2]
print('Sensors SDSP XPERM exact:',*a,sep='\n')
for d in ('chre','vendor_flame_ssc_gate','vendor_flame_slpi_start','hal_sensors_default','shell'):
 a=xp(full,d,'vendor_flame_sdsp_rpc_device')
 assert len(a)==1 and 'xperm entries=0; conditional_rules=none' in a[0],(d,a)
 print(a[0])
print('PASS: CHRE prior heap xperm unaffected; only designated sensors SDSP explicit reviewed ioctl xperms')
