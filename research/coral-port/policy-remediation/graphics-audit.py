#!/usr/bin/env python3
"""Research-only transform of a private CIL copy, not a vendor image editor.
It intentionally leaves property and socket blockers unchanged.
No original vendor or platform file is modified.
"""
from pathlib import Path
import sys, hashlib, difflib
expected = '5caaf89425af5d550d19e1f1b7f40f70923b5f15f60afdac20c6ad8d018f7cdc'
p=Path(sys.argv[1])
b=p.read_bytes()
if hashlib.sha256(b).hexdigest()!=expected:
    raise SystemExit('wrong exact F15-policy input')
text=b.decode('utf-8')
orig=text
for d in ('surfaceflinger_202604','bootanim_202604','system_server_202604'):
    old=f'(allow {d} sysfs_202604 (file (read open getattr)))\n'
    new=f'(allow {d} sysfs_gpu_202604 (file (read open getattr)))\n'
    assert text.count(old)==1
    text=text.replace(old,new)
# Android 17's stock gpu_sphal_domain and graphics allocator client rules already
# provide all these GPU-file/mapper permissions to every non-isolated app type
# from this exact merged policy; explicit all-app grants add only illegal isolated_app.
for line in (
 '(allow appdomain sysfs_gpu_202604 (file (ioctl read getattr lock map open watch watch_reads)))\n',
 '(allow appdomain hal_graphics_mapper_service_202604 (service_manager (find)))\n',
):
    assert text.count(line)==1
    text=text.replace(line,'')
if len(sys.argv)==3:
    assert sys.argv[2]=='--diff'
    sys.stdout.writelines(difflib.unified_diff(orig.splitlines(True), text.splitlines(True), 'exact-f15-vendor.cil', 'graphics-audit-only.cil'))
else:
    sys.stdout.write(text)
