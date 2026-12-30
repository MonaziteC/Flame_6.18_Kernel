#!/usr/bin/env python3
"""Research-only socket contraction. Input must be the exact graphics-audit CIL.
No property rule, actual vendor, Bluetooth HAL or rmt_storage executable changes.
"""
from pathlib import Path
import hashlib,difflib,sys
b=Path(sys.argv[1]).read_bytes()
assert hashlib.sha256(b).hexdigest()=='4ca3e785f9cf0f9d1316998a82a4fe5911dab9f97cac5b0169cad962595c6d0c'
orig=b.decode('utf-8'); t=orig
changes={
 '(allow rmt_storage self (socket (ioctl read write create getattr setattr lock append map bind connect getopt setopt shutdown)))':
 '(allow rmt_storage self (socket (read write create getattr setattr lock append map bind connect getopt setopt shutdown)))',
 '(allow hal_bluetooth_default self (socket (read write create bind ioctl)))':
 '(allow hal_bluetooth_default self (socket (read write create bind)))',
 '(allow hal_bluetooth_default self (bluetooth_socket (ioctl getopt setopt shutdown)))':
 '(allow hal_bluetooth_default self (bluetooth_socket (ioctl getopt setopt shutdown)))\n'
 '; Actual AArch64 HAL’s sole ioctl is HCIDEVDOWN, command 0x400448ca.\n'
 '(allowx hal_bluetooth_default self (ioctl bluetooth_socket (0x48ca)))',
}
for old,new in changes.items():
 assert t.count(old)==1
 t=t.replace(old,new)
# Preserve original specialized QRTR rules and actual BT permissions.
assert '(allowx rmt_storage self (ioctl qipcrtr_socket ((range 0xc300 0xc305))))' in t
if len(sys.argv)==3:
 assert sys.argv[2]=='--diff'
 sys.stdout.writelines(difflib.unified_diff(orig.splitlines(True),t.splitlines(True),'graphics-audit-only.cil','graphics-socket-audit-only.cil'))
else:
 sys.stdout.write(t)
