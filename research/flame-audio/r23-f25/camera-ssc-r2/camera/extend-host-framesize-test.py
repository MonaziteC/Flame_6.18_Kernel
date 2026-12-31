#!/usr/bin/env python3
"""Extend the checked-in upstream F25 unit fixture without modifying it."""
import sys
from pathlib import Path
i,o=map(Path,sys.argv[1:]); source=i.read_text()
k=' ic.stride=RAW_STRIDE;ic.frameSize=RAW_BYTES-1;'
assert source.count(k)==1
source=source.replace(k,
' ic.stride=RAW_STRIDE;ic.frameSize=0;assert(d.configure(ic,{std::ref(oc)},false)==-EINVAL);\n'
' puts("PASS zero sizeimage previously forwarded is rejected");\n'+k)
o.write_text(source)
