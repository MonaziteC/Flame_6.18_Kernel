#!/usr/bin/env python3
"""R16 changes no device tree; exact compiled R15+AOD DTB must be retained."""
import hashlib,sys
from pathlib import Path
assert len(sys.argv)==3,'usage: verify-r16-dtb.py EXACT_R15_AOD_DTB COMPILED_R16_DTB'
old,new=(Path(x).read_bytes() for x in sys.argv[1:])
expect='979fc5a6db7246164550792a22793cc5ccf2b17b8839b325378016b4e9d01a1b'
assert hashlib.sha256(old).hexdigest()==expect
assert old==new, 'R16 must not change any device-tree byte'
print('PASS R15+AOD and R16 compiled DTB byte-for-byte:',expect)
