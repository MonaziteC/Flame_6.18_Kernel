#!/usr/bin/env python3
"""Prepare exact R10→R11 reviewed local payloads. No raw write and no image clone."""
import argparse, json, os
from pathlib import Path
import assemble as A
REPLACEMENTS=(
 ('/lib64/sensors.ssc.so','v2','sensors.ssc.als-prox-reviewed-v2.so','43dbed65fa9b79904b5fe45b934b836f6b765828290eaeb87faa914b810df049',656792),
 ('/bin/flame_sscrpcd','a2','work/final/flame_sscrpcd','417904a83448bf7a8750a93d37155a4635299bdf61967d617387c0dfa645801b',9632),
 ('/bin/flame_ssc_gate','a2','work/final/flame_ssc_gate','afcf34fce1c8fc354229a79f0f65448ca4d791fd8f5f151bace47b4f340b40f4',49792),
 ('/etc/init/init.flame618.rc','a2','work/init.flame618.rc','9dd6df486b0b8974cc506d2a10b716b2b26c38cb2a9aa4dce9d7395d9ba2a52c',2273),
 ('/etc/init/vendor.sensors.sscrpcd.rc','a2','work/vendor.sensors.sscrpcd.rc','2a07db6c3869a7914d1da3963325ab64c5d2f280b72172b125ba65415346ff7d',8954),
)
APPEND='/etc/selinux/vendor_property_contexts'
FRAGMENTS=(
 ('diag','recovery-diagnostic-property_contexts.add','b58f5fdae2cc6a13f94e7da6c94c9cefea1a9102670cd3b0fa2e215f241cf715',245),
 ('a2','proactive-property_contexts.add','34f4cd42e25e1bf5bf98d47e183e95d664b000aadb7c5d25630b99b4ffe1bd13',590),
)
PROPS={
 'vendor.flame.sensor.recovery_diag':('vendor_flame_ssc_ready_prop','string'),
 'vendor.flame.sensor.watch_started':('vendor_flame_first_hal_prop','bool'),
 'vendor.flame.sensor.watch_running_observed':('vendor_flame_first_hal_prop','bool'),
 'vendor.flame.sensor.proactive_attempted':('vendor_flame_first_hal_prop','bool'),
 'vendor.flame.sensor.proactive_listener_started':('vendor_flame_first_hal_prop','bool'),
 'vendor.flame.sensor.proactive_phase':('vendor_flame_ssc_ready_prop','enum watching seen retire attach listener_ready failed'),
}
def check_append(old,frags):
    names={}
    for line in old.decode().splitlines():
        v=line.split('#',1)[0].split()
        if v:names.setdefault(v[0],[]).append(v)
    found={}
    for frag in frags:
        A.req(frag.endswith(b'\n') and b'\0' not in frag and frag not in old,'append fragment malformed/duplicate')
        for line in frag.decode().splitlines():
            v=line.split('#',1)[0].split()
            if not v:continue
            A.req(v[0] not in names and v[0] not in found and v[0] in PROPS,('duplicate or unexpected property',v))
            label,typ=PROPS[v[0]]
            A.req(v[1:]==['u:object_r:'+label+':s0','exact']+typ.split(),('unexpected property authority/type',v))
            found[v[0]]=v
    A.req(set(found)==set(PROPS),'exact property name set')
    return old+b''.join(frags)
def main():
    p=argparse.ArgumentParser(__doc__)
    for arg in ('base','v2','a2','diag','out'):p.add_argument('--'+arg,type=Path,required=True)
    a=p.parse_args();base=A.local_file(a.base);out=A.new_path(a.out)
    A.req(base.stat().st_size==A.SIZE and A.sha(base)==A.R10_SHA,'immutable R10 base mismatch')
    dirs={k:getattr(a,k).resolve(strict=True) for k in ('v2','a2','diag')}
    A.req(all(d.is_dir() for d in dirs.values()),'expected explicit agent directories')
    used=[]
    def read(area,name,sha,size):
        f=A.local_file(dirs[area]/name)
        A.req(f.is_relative_to(dirs[area]) and not f.samefile(base) and all(not f.samefile(x) for x in used),'input alias/escape')
        used.append(f);b=f.read_bytes();A.req(len(b)==size and A.h(b)==sha,('reviewed file lock mismatch',name));return b
    loaded={p:read(area,name,sha,n) for p,area,name,sha,n in REPLACEMENTS}
    old=A.cat(base,APPEND);A.req(A.h(old)==A.PINNED[APPEND][0] and old.endswith(b'\n'),'old exact property prefix')
    loaded[APPEND]=check_append(old,[read(*r) for r in FRAGMENTS])
    A.req(set(loaded)==set(A.PINNED),'exact six replacement paths')
    manifest=dict(schema='flame-f25-r11-existing-inodes-v1',r10_sha256=A.R10_SHA,offline_fs_wtime=A.FROZEN_FS_WTIME,
                  payloads=[dict(path=path,input=Path(path).name,bytes=len(b),sha256=A.h(b)) for path,b in sorted(loaded.items())])
    raw=(json.dumps(manifest,indent=2)+'\n').encode()
    if A.FROZEN_MANIFEST_SHA:A.req(A.h(raw)==A.FROZEN_MANIFEST_SHA,'frozen manifest mismatch')
    out.mkdir(mode=0o700);d=out/'payloads';d.mkdir(mode=0o700)
    for path,b in sorted(loaded.items()):
        with (d/Path(path).name).open('xb') as f:os.fchmod(f.fileno(),0o600);f.write(b)
    with (out/'manifest.json').open('xb') as f:os.fchmod(f.fileno(),0o600);f.write(raw)
    print('Prepared six reviewed files; exact manifest SHA',A.h(raw),'no clone or base write')
if __name__=='__main__':main()
