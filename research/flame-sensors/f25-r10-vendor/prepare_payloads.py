#!/usr/bin/env python3
"""Reproduce exact reviewed R10 payload manifest from authorized local files.
No image clone or mutation. Proprietary input/candidate payloads not included.
"""
import argparse, json, os
from pathlib import Path
import assemble as A

# Frozen candidate source identity, reviewed A2/A3/A5 inputs only.
MANIFEST_SHA='beb528c1ae2e4abc3137e75dabbcb8309b1ae2adb120fc679a82f290b48d08a5'
OFFLINE_FS_WTIME=1798735888
# path | area | input filename | exact expected input SHA256
REPLACEMENTS=(
 ('/lib64/libash.so','ash',None,'e734ef4b76fb78fec8bdd4d404f1068019062ec04ef25750fd530cfa3f2c6170'),
 ('/lib64/sensors.ssc.so','a3','candidate/sensors.ssc.so','2983cdbbfb63d83feb6ae17e840c2d1a28013b614cbcccd423c172b6d1192894'),
 ('/bin/flame_sensor_seed','a3','candidate/flame_sensor_seed','a2d435238ff31a84dc6702d3f33d6106a38f60d48185fb1b4ccae8a899e19c05'),
 ('/etc/init/flame-sensor-seed.rc','a3','candidate/flame-sensor-seed.rc','ec828a204b385baa57c78f37e3203c895887459a216535ff41c373b257e610ae'),
 ('/bin/flame_sscrpcd','a2work','flame_sscrpcd','ac635dc59ed283d6b15ca192b17327b221b4fb20591510584cb5614116c6e2ff'),
 ('/bin/flame_ssc_gate','a2work','flame_ssc_gate','7b57d3cafdce9d8832d62498ed6cc6230fc7a29970b6f7b1e134c72e293293db'),
 ('/etc/init/android.hardware.sensors@2.0-service-multihal.rc','a2work','android.hardware.sensors@2.0-service-multihal.rc','db8b276fe901126a62a65571bc9feaba1579c2b3f69b8774c69c11489407797f'),
 ('/etc/init/init.flame618.rc','a2work','init.flame618.rc','c6d0dd3ec0105f0c6bb9afe9c5f20f1369ff3ceacab8d5b708b76e35356bac67'),
 ('/etc/init/vendor.sensors.sscrpcd.rc','a2work','vendor.sensors.sscrpcd.rc','1c7228a4a35cc7b7f3a42380d5790d74364a3626a002f7cc867b1cf416140b31'),
)
APPENDS=(
 ('/etc/selinux/vendor_property_contexts',(('a2','recovery-property_contexts.add','c72635a7b8d43445751dbf004f332ca857a0243ad5c5eb69bea4c4c86f9dbf35'),)),
 ('/etc/selinux/vendor_file_contexts',(('a3','catalog.file_contexts','770b3d9e9f90c5fc71ecb532a9aa4da7728f6bc552b3ff5b14c27d50a3d56a5f'),)),
 ('/etc/selinux/vendor_sepolicy.cil',(('a2','recovery-epoch.cil','506eee44d0260d0a622aa06d5aa89a28764ec41b1ed7b9c05c6e4cdfc2ad17e5'),('a3','catalog.cil','c67bb23e323a8e6722ae146ebdfa1bdb00818f035f3e8527ae7bbc0c2a5555bb'))),
)

def main():
    p=argparse.ArgumentParser(__doc__)
    for arg in ('base','ash','a2work','a2','a3','out'):p.add_argument('--'+arg,type=Path,required=True)
    a=p.parse_args();base=A.local_file(a.base);output=A.new_path(a.out)
    A.req(base.stat().st_size==A.SIZE and A.sha(base)==A.R9_SHA,'immutable exact R9 base mismatch')
    dirs={k:getattr(a,k).resolve(strict=True) for k in ('a2work','a2','a3')};dirs['ash']=A.local_file(a.ash)
    A.req(all(d.is_dir() for k,d in dirs.items() if k!='ash'),'expected explicit agent build directories')
    loaded={}; used=[]
    def read(area,name,sha):
        f=A.local_file(dirs[area]/name if name is not None else dirs[area]);
        A.req(not f.samefile(base) and all(not f.samefile(x) for x in used),'input alias');used.append(f)
        if name is not None:A.req(f.is_relative_to(dirs[area]),'payload escaped agent input directory')
        b=f.read_bytes();A.req(A.h(b)==sha,('input exact SHA mismatch',f.name));return b
    for path,area,name,sha in REPLACEMENTS:loaded[path]=read(area,name,sha)
    for path,frags in APPENDS:
        b=A.cat(base,path);A.req(A.h(b)==A.PINNED[path][0] and b.endswith(b'\n'),'base contexts exact prefix')
        for area,name,sha in frags:
            fragment=read(area,name,sha)
            A.req(fragment.endswith(b'\n') and b'\0' not in fragment and fragment not in b,'duplicate or malformed fragment')
            b+=fragment
        loaded[path]=b
    A.req(set(loaded)==set(A.PINNED),'exact twelve pending target paths')
    payloads=[dict(path=path,input=Path(path).name,bytes=len(b),sha256=A.h(b)) for path,b in sorted(loaded.items())]
    m=dict(schema='flame-f25-r10-existing-inodes-v1',r9_sha256=A.R9_SHA,offline_fs_wtime=OFFLINE_FS_WTIME,payloads=payloads)
    text=(json.dumps(m,indent=2)+'\n').encode()
    A.req(A.h(text)==MANIFEST_SHA,'reviewed final manifest digest mismatch')
    output.mkdir(mode=0o700); d=output/'payloads';d.mkdir(mode=0o700)
    for path,b in loaded.items():
        with (d/Path(path).name).open('xb') as f:os.fchmod(f.fileno(),0o600);f.write(b)
    with (output/'manifest.json').open('xb') as f:os.fchmod(f.fileno(),0o600);f.write(text)
    print('Prepared twelve local payloads, exact manifest SHA',A.h(text),'no image clone or mutation.')

if __name__=='__main__':main()
