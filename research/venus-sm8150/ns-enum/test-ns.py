"""Offline checks only. Run with python3 test-ns.py B.dtb."""
from pathlib import Path
import hashlib
import re
import struct
import subprocess
import sys
import tempfile

dtb = Path(sys.argv[1])
if not __debug__ or hashlib.sha256(dtb.read_bytes()).hexdigest() != 'ff0ed544a30f5447c8a4fd39beab9b433826c077b62dc8db38e3fb13a949b452':
    raise ValueError("Need original B DTB and Python assertions")
dts = subprocess.check_output(['dtc', '-q', '-q', '-q', '-I', 'dtb', '-O', 'dts', dtb], text=True)
ph = int(subprocess.check_output(['fdtget','-t','x',dtb,'/soc@0/iommu@15000000','phandle']),16)
spec = [(ph,0x2300,0x60),(ph,0x2304,0x60),(ph,0x2301,4),(ph,0x2303,0x20)]
other = []
found = 0
for prop in re.findall(r'\biommus = <([^>]+)>;', dts):
    cells = [int(v,0) for v in prop.split()]
    assert len(cells)%3 == 0
    triples = list(zip(*[iter(cells)]*3))
    if triples == spec:
        found += 1
    else:
        other.extend(t for t in triples if t[0] == ph)
assert found == 1 and other
def expand(t):
    _,sid,mask = t
    return {v for v in range(65536) if (v^sid)&~mask == 0}
ns = expand(spec[0])
secure = set().union(*map(expand,spec[1:]))
assert len(ns)==4 and len(secure)==8 and ns.isdisjoint(secure)
assert all((ns|secure).isdisjoint(expand(t)) for t in other)
print('NS',list(map(hex,sorted(ns))),'secure',len(secure),'other tuples',len(other),'no overlap')

script = Path(__file__).with_name('enum.sh').read_text()
body = script[script.index('check_idle()'):script.index('if [ "$mode" = verify ]')]
with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    def write(path,data):
        path.parent.mkdir(parents=True,exist_ok=True)
        path.write_bytes(data)
    node = root/'proc/device-tree/soc@0/video-codec@aa00000'
    dev = root/'sys/bus/platform/devices/aa00000.video-codec'
    dev.mkdir(parents=True)
    group = root/'sys/kernel/iommu_groups/29'
    members = group/'devices'
    members.mkdir(parents=True)
    (dev/'iommu_group').symlink_to(group)
    member = members/dev.name
    member.symlink_to(dev)
    for i in range(4):
        write(root/f'sys/class/remoteproc/remoteproc{i}/state',b'running\n')
    write(root/'sys/module/flame_venus_enum/parameters/ns_ready',b'Y\n')
    write(node/'status',b'okay\0')
    write(node.parent/'iommu@15000000/phandle',struct.pack('>I',ph))
    code = 'set -eu\nfail() { echo "$*"; exit 1; }\nnode=$1\ndev=$2\n'+body.replace('/sys/',tmp+'/sys/').replace('/proc/',tmp+'/proc/')+'verify_ns\n'
    def check(data,expected):
        write(node/'iommus',data)
        r = subprocess.run(['sh','-c',code,'sh',node,dev],capture_output=True,text=True)
        assert (r.returncode==0)==expected,(r.stdout,r.stderr)
    good = struct.pack('>III',*spec[0])
    check(good,True)
    for bad in (good[:-1],good+good,struct.pack('>III',ph+1,0x2300,0x60),struct.pack('>III',*spec[1]),good[:-1]+b'\x00'):
        check(bad,False)
    (members/'extra').symlink_to(root)
    check(good,False)
    (members/'extra').unlink()
    member.unlink()
    check(good,False)
    member.symlink_to(root)
    check(good,False)
    print('verify_ns: valid passed, 8 invalid cases rejected')
