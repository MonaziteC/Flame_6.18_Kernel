#!/usr/bin/env python3
"""Offline host policy query for read-only exact SSC readiness gate."""
import subprocess,sys
q,base,full=sys.argv[1:]
old=[];new=[]
existing=['init','vendor_init','ueventd','vendor_flame_audio_verify','shell','system_server','sensors','chre','hal_sensors_default','hal_contexthub_default']
for d in existing:
    for t in ('sysfs','sysfs_ssr'):
        for p in ('getattr','open','read','write'):
            old.append((d,t,'file',p));new.append((d,t,'file',p))
    for t in ('vendor_flame_slpi_gate_name','vendor_flame_slpi_gate_state'):
        for p in ('getattr','open','read','write'):new.append((d,t,'file',p))
# Gate required/forbidden specific operations, not broad permissions.
G='vendor_flame_ssc_gate';R='vendor_flame_sensor_seed'
allow=[(G,t,'file',p) for t in ('vendor_flame_slpi_gate_name','vendor_flame_slpi_gate_state') for p in ('getattr','open','read')]
allow += [(G,G,'qipcrtr_socket',p) for p in ('create','bind','read','write','getattr')]
allow += [(G,'vendor_flame_ssc_ready_prop','property_service','set'),(G,'vendor_flame_sensor_gate_prop','file','read'),(G,'boot_status_prop','file','read')]
allow += [(R,'vendor_flame_sensor_gate_prop','property_service','set'),('vendor_init','vendor_flame_sensor_gate_prop','property_service','set')]
deny=[(G,t,'file',p) for t in ('sysfs','sysfs_ssr') for p in ('open','read','write')]
deny += [(G,t,'file','write') for t in ('vendor_flame_slpi_gate_name','vendor_flame_slpi_gate_state')]
deny += [(G,G,'qipcrtr_socket',p) for p in ('ioctl','connect','setopt','getopt')]
deny += [(G,'vendor_flame_sensor_gate_prop','property_service','set'),('vendor_init','vendor_flame_ssc_ready_prop','property_service','set'),(R,'vendor_flame_ssc_ready_prop','property_service','set')]
deny += [(G,'vendor_flame_sdsp_rpc_device','chr_file',p) for p in ('open','read','write','ioctl')]
deny += [(G,'dmabuf_system_heap_device','chr_file','open'),(G,'persist_block_device','blk_file','open')]
def get(policy,cs):
    cs=list(dict.fromkeys(cs))
    r=subprocess.run([q,policy,'/dev/stdin'],input=''.join(' '.join(x)+'\n' for x in cs),capture_output=True,text=True,check=True)
    v={}
    for l in r.stdout.splitlines():
        if l.startswith('libsepol.'):continue
        status,*keys=l.split();assert status in ('YES','NO');v[tuple(keys)]=status
    assert len(v)==len(cs);return v
b=get(base,old);n=get(full,new+allow+deny)
assert all(b[k]==n[k] for k in old)
# The existing vendor-init may start the physical SLPI via its state leaf.
assert all(n[('vendor_init','vendor_flame_slpi_gate_state','file',p)]=='YES' for p in ('getattr','open','read','write'))
# Old audio verifier's existing legacy sysfs_ssr read stays; no grant on actual
# new type that it could not formerly access through generic sysfs.
assert all(n[('vendor_flame_audio_verify','vendor_flame_slpi_gate_state','file',p)]=='NO' and n[('vendor_flame_audio_verify','vendor_flame_slpi_gate_name','file',p)]=='NO' for p in ('open','read','write'))
assert all(n[k]=='YES' for k in allow)
assert all(n[k]=='NO' for k in deny)
print('Existing 80 original generic/legacy permissions unchanged. New exact leaf permissions:')
for k in new:
    if k not in b:print(*k,n[k])
print('Required/forbidden independent exact AV checks:')
for k in allow+deny:print(*k,n[k])
print('PASS: Gate cannot read generic sysfs/old sysfs_ssr, write either leaf, initiate FastRPC, allocate DMA, open physical persist or publish registry readiness. Vendor-init state write preserved; old verifier unchanged.')
