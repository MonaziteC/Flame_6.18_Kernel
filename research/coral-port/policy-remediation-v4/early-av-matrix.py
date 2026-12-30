#!/usr/bin/env python3
"""Independent AV matrix; host policydb queries only, no load or compile."""
from pathlib import Path
import re,subprocess,sys
q,base,full,*component_cils=sys.argv[1:]
W='vendor_flame_slpi_start';G='vendor_flame_ssc_gate';R='vendor_flame_sensor_seed';S='sensors';C='chre';state='vendor_flame_slpi_gate_state';name='vendor_flame_slpi_gate_name';marker='vendor_flame_slpi_manual_marker';dev='vendor_flame_sdsp_rpc_device';heap='dmabuf_system_heap_device'
old=[];new=[];allowed=[];denied=[]
def add(lst,d,t,c,ps):lst.extend((d,t,c,p) for p in ps.split())
# Existing policy actual baseline (no new geo devices) vs final. This round
# does not introduce CHRE/Oslo permissions; original real CHRE heap access intact.
for p in ('getattr open read ioctl write append map setattr',):add(old,C,heap,'chr_file',p)
new+=old
# Real handler/transition and library/safe metadata access from the new service.
allowed += [('init',W,'process','transition'),(W,'vendor_flame_slpi_start_exec','file','entrypoint'),('init',S,'process','transition'),(S,'sensors_exec','file','entrypoint')]
for d in (W,G):
    add(allowed,d,'vendor_file','dir','search getattr')
    add(allowed,d,'vendor_file','file','getattr open map read')
    add(allowed,d,'sysfs','dir','search getattr')
    add(allowed,d,'sysfs','filesystem','getattr')
    add(allowed,d,'bootloader_prop','file','open read getattr map')
    add(allowed,d,'build_vendor_prop','file','open read getattr map')
    add(allowed,d,'vendor_default_prop','file','open read getattr map')
    add(allowed,d,'boot_status_prop','file','open read getattr map')
add(allowed,W,'selinuxfs','file','getattr open read')
for t in (marker,name):add(allowed,W,t,'file','getattr open read')
add(allowed,W,state,'file','getattr open read write')
for t in (marker,name,state):add(allowed,G,t,'file','getattr open read')
add(allowed,G,dev,'chr_file','getattr')
add(allowed,S,dev,'chr_file','getattr open read ioctl')
add(allowed,S,heap,'chr_file','getattr open read ioctl')
add(allowed,S,'sensors_persist_file','dir','getattr search open read write add_name remove_name')
add(allowed,S,'sensors_persist_file','file','getattr open read write create setattr unlink rename')
for pset,owner,readers in (
    ('vendor_flame_slpi_worker_prop',W,(W,G,S,'vendor_init')),
    ('vendor_flame_listener_reg_prop',S,(S,G)),
    ('vendor_flame_first_hal_prop','vendor_init',(W,G,S,'vendor_init')),
    ('vendor_flame_ssc_ready_prop',G,(G,S,'vendor_init')),
    ('vendor_flame_sensor_gate_prop',R,(W,G,S,'vendor_init'))):
    allowed.append((owner,pset,'property_service','set'))
    for d in readers:add(allowed,d,pset,'file','open read getattr map')
add(allowed,'vendor_init','vendor_flame_sensor_gate_prop','property_service','set')
# All three actual service domains have proper POSIX property socket routes.
for d in (W,G,S):
    add(allowed,d,'property_socket','sock_file','write')
    add(allowed,d,'init','unix_stream_socket','connectto')
add(allowed,G,G,'qipcrtr_socket','create bind read write getattr')
for d in (W,G):
    for t in ('sysfs','sysfs_ssr'):add(denied,d,t,'file','open read write')
    add(denied,d,'persist_block_device','blk_file','open read write ioctl')
    add(denied,d,heap,'chr_file','open read write ioctl')
    add(denied,d,dev,'chr_file','open read write ioctl map')
for t in (name,marker):add(denied,W,t,'file','write append setattr')
for t in (name,marker,state):add(denied,G,t,'file','write append')
add(denied,W,W,'qipcrtr_socket','create bind read write ioctl connect')
add(denied,G,G,'qipcrtr_socket','ioctl connect setopt getopt')
add(denied,W,W,'capability','sys_admin sys_rawio dac_override dac_read_search')
add(denied,W,'selinuxfs','file','write append')
add(denied,W,'vendor_file','file','write append')
add(denied,C,dev,'chr_file','open read ioctl write map')
add(denied,S,dev,'chr_file','write append map')
for d,p in ((W,'vendor_flame_sensor_gate_prop'),(W,'vendor_flame_ssc_ready_prop'),(W,'vendor_flame_listener_reg_prop'),(G,'vendor_flame_slpi_worker_prop'),(S,'vendor_flame_slpi_worker_prop'),(S,'vendor_flame_ssc_ready_prop'),(S,'vendor_flame_first_hal_prop'),(G,'vendor_flame_listener_reg_prop'),(G,'vendor_flame_first_hal_prop'),('vendor_init','vendor_flame_slpi_worker_prop')):add(denied,d,p,'property_service','set')
def get(policy,checks):
    checks=list(dict.fromkeys(checks));r=subprocess.run([q,policy,'/dev/stdin'],input=''.join(' '.join(k)+'\n' for k in checks),capture_output=True,text=True,check=True)
    out={}
    for line in r.stdout.splitlines():
        if line.startswith('libsepol.'):continue
        v,*k=line.split();assert v in ('YES','NO'),line;out[tuple(k)]=v
    assert len(out)==len(checks);return out
b=get(base,old);n=get(full,new+allowed+denied)
errors=[]
for k in old:
    if b[k]!=n[k]:errors.append(('changed old CHRE',k,b[k],n[k]))
for k in allowed:
    if n[k]!='YES':errors.append(('missing legitimate minimum',k,n[k]))
for k in denied:
    if n[k]!='NO':errors.append(('prohibited privilege',k,n[k]))
for k in dict.fromkeys(new+allowed+denied):print(*k,n[k])
texts=[Path(p).read_text() for p in component_cils];types=set();ds=set()
for txt in texts:
    types.update(re.findall(r'^\(type (\S+)\)',txt,re.M))
    for m in re.finditer(r'^\(typeattributeset domain \(([^()]+)\)\)',txt,re.M):ds.update(m.group(1).split())
for d in list(ds):
    if d.endswith('_202604') and d[:-7] in types:ds.add(d[:-7])
ds=sorted(ds&types);assert len(ds)>=460
writers={k[0] for k,v in get(full,[(d,state,'file','write') for d in ds]).items() if v=='YES'}
print('Exact leaf writer AV domain scan',len(ds),'domains ->', sorted(writers))
if writers!={W,'vendor_init','ueventd'}:errors.append(('unexpected writer domains',writers))
print('Preserved platform vendor_init and ueventd inherited sysfs_type rights; no added explicit vendor-init write; source RC only worker writes state.')
if errors:
    for e in errors:print('FAIL',e,file=sys.stderr)
    sys.exit(1)
print('All',len(set(new+allowed+denied)),'specific early positive/negative/legacy checks PASS')
