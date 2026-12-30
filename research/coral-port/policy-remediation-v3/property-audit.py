#!/usr/bin/env python3
"""Offline source-only contraction of previously verified graphics/socket CIL.
No vendor image edits, policy load, disabled assertions, or Android system edits.
Stdout only. Input must be byte-exact prior audit text or original F15d RC.
"""
from pathlib import Path
import argparse,hashlib,difflib,sys
p=argparse.ArgumentParser();p.add_argument('kind',choices=('cil','rc'));p.add_argument('input',type=Path);p.add_argument('--diff',action='store_true');a=p.parse_args()
b=a.input.read_bytes();old=b.decode('utf-8');t=old
if a.kind=='cil':
    assert hashlib.sha256(b).hexdigest()=='cc19dd880bd3ed6a51da12b423a9bf8de94bbccb245a56938e54c32edc922393', 'not the reviewed graphics/socket intermediate'
    for s in ('(allow vendor_init_202604 use_memfd_prop_202604 (property_service (set)))',
              '(allow vendor_init_202604 default_prop_202604 (property_service (set)))',
              '(allow vendor_init_202604 default_prop_202604 (file (read getattr map open)))'):
        assert t.count(s+'\n')==1
        t=t.replace(s+'\n','')
    # Keep specific legal reads and system_prop/exported_system_prop grants.
    # Do not spoof app targets or vendor API level, retype a system property, or
    # remove the old rescue value. Runtime UUID ashmem gate remains required.
    assert hashlib.sha256(t.encode()).hexdigest()=='0b0a100bb9e2d0a68100342cb6ff9403f7bc824302ed82530e5f5a140d62a302'
    names=('graphics-socket-audit-only.cil','vendor-strict-base.cil')
else:
    assert hashlib.sha256(b).hexdigest()=='65f8a1b73609d25a9a67990bbfd38c8ad8a10e30994afe8697712294a21004ad','not actual F15d memfd RC'
    assert old=='on early-init\n    setprop sys.use_memfd true\n\non post-fs\n    setprop sys.use_memfd true\n'
    t=('# No vendor override of the platform-owned sys.use_memfd property.\n'
       '# Native ACK Rust ashmem is required on the booted kernel.\n'
       '# Android libcutils selects the actual supported shared-memory UAPI.\n')
    names=('a/vendor/etc/init/flame_memfd.rc','b/vendor/etc/init/flame_memfd.rc')
if a.diff:sys.stdout.writelines(difflib.unified_diff(old.splitlines(True),t.splitlines(True),*names))
else:sys.stdout.write(t)
