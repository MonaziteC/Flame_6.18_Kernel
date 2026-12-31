#!/usr/bin/env python3
"""Verify exact source-derived ELF candidate ABI, no deployment."""
import argparse
from pathlib import Path
import subprocess
import patch_watchdog as patch

p=argparse.ArgumentParser(__doc__)
p.add_argument("stock",type=Path)
p.add_argument("candidate",type=Path)
p.add_argument("--readelf",default="readelf")
p.add_argument("--objdump",default="llvm-objdump")
a=p.parse_args()
s=a.stock.read_bytes(); c=a.candidate.read_bytes()
expected,bid=patch.candidate(s)
assert expected==c and patch.sha(c)==patch.EXPECTED_SHA256
assert len(s)==len(c)==33160
at,note=patch.verify_stock(s)
changed={i for i,(x,y) in enumerate(zip(s,c)) if x!=y}
assert len(changed)==37 and changed <= set(range(at,at+28)) | set(range(note,note+16))
for opt in ("-hW","-lW","-dW","-Ws","-rW","-SW"):
    before=subprocess.check_output([a.readelf,opt,str(a.stock)])
    after=subprocess.check_output([a.readelf,opt,str(a.candidate)])
    assert before==after,opt
    print("PASS unchanged ELF",opt)
old_notes=subprocess.check_output([a.readelf,"-n",str(a.stock)]).decode()
new_notes=subprocess.check_output([a.readelf,"-n",str(a.candidate)]).decode()
assert old_notes.replace(patch.STOCK_BUILD_ID.hex(),bid.hex())==new_notes
print("PASS distinct GNU Build-ID",bid.hex())
# Only the short edited decision window is displayed; unchanged original
# library code is not redistributed.
result=subprocess.check_output([a.objdump,"-d","--start-address=0x4cb0","--stop-address=0x4ccc",str(a.candidate)]).decode()
for word in patch.replacement():assert f"{word:08x}" in result,hex(word)
assert "adr\tx19, 0x1e54" in result
assert c[0x4ccc:0x4d20]==s[0x4ccc:0x4d20]
print("PASS exact seven replacement instructions, genuine-expiration path unchanged")
print("PASS exact candidate SHA256",patch.sha(c))
