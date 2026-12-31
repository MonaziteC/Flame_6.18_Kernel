#!/usr/bin/env python3
"""Compile exact production flow helpers in a userspace API fixture.
The kernel's scheduling, refcount, networking, DT and IRQ primitives are
not themselves emulated as Android/Linux ABI proof.
"""
import os,re,subprocess,tempfile
from pathlib import Path
p=Path(__file__).resolve().parent
s=(p/'work/af_qrtr.c').read_text()
names=['qrtr_legacy_drop','qrtr_legacy_clear_flow','qrtr_legacy_wait','qrtr_legacy_resume','qrtr_legacy_cancel_socket','qrtr_tx_resume','qrtr_tx_wait','qrtr_tx_flow_failed']
code=[]
for n in names:
 m=re.search(r'^static [^\n]*\b'+n+r'\([^;]*?\n\}',s,re.M|re.S)
 # function definition spans semicolons; terminate exclusively at column-0 brace
 m=re.search(r'^static [^\n]*\b'+n+r'\([^\n]*\n.*?^\}',s,re.M|re.S)
 if not m: raise SystemExit(n)
 code.append(m.group())
structs=[]
for n in ['qrtr_cb','qrtr_legacy_waiter','qrtr_tx_flow']:
 m=re.search(r'^struct '+n+r' \{.*?^\};',s,re.M|re.S)
 assert m,n
 structs.append(m.group())
constants=re.findall(r'^#define QRTR_(?:TX_FLOW|LEGACY_(?:FLOW|NODE)_WAITERS)[^\n]*',s,re.M)
assert len(constants)==4,constants
fixture=(p/'fixture.c').read_text().replace('/* EXTRACT_STRUCTS */','\n'.join(structs+constants)).replace('/* EXTRACT_FUNCTIONS */','\n\n'.join(code))
with tempfile.TemporaryDirectory(prefix='flame-qrtr-fixture-') as d:
 src=Path(d)/'fixture.c';bin=Path(d)/'fixture';src.write_text(fixture)
 subprocess.run(['cc','-std=gnu11','-g','-O1','-Wall','-Wextra','-Werror','-Wno-sign-compare','-fsanitize=address,undefined','-fno-omit-frame-pointer','-pthread',str(src),'-o',str(bin)],check=True)
 subprocess.run([str(bin)],check=True,timeout=30)
