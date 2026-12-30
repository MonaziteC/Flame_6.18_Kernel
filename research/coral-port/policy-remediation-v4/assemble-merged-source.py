#!/usr/bin/env python3
"""Reproduce reviewed privately merged vendor source rules from exact inputs.
Stdout is private derived vendor CIL. Never publish/install this until separate
strict checks on matching platform inputs and user-authorized packaging.
"""
import hashlib,sys
from pathlib import Path
root=Path(sys.argv[1]);here=Path(__file__).resolve().parent;pieces=[]
for line in (here/'final-rule-inputs.sha256').read_text().splitlines():
    digest,filename=line.split()
    if Path(filename).name!=filename:raise SystemExit('unsafe fragment name')
    raw=(root/filename).read_bytes()
    if hashlib.sha256(raw).hexdigest()!=digest:raise SystemExit('unexpected source hash: '+filename)
    if filename!='vendor-strict-base.cil' and b'(neverallow' in raw:raise SystemExit('audit assertions are separate inputs')
    pieces.append(raw)
out=b'\n'.join(pieces)+b'\n'
if hashlib.sha256(out).hexdigest()!=(here/'final-merged-vendor.sha256').read_text().strip():raise SystemExit('merged source hash mismatch')
sys.stdout.buffer.write(out)
