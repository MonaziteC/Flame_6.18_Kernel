#!/usr/bin/env python3
"""Host-only ASan/UBSan fixture extracting the actual candidate functions.
No real kernel, DSP, device, QMI or policy calls are used by this fixture."""
import argparse,re,subprocess,tempfile
from pathlib import Path
P=Path(__file__).resolve().parent
ap=argparse.ArgumentParser()
ap.add_argument('patched_kernel',type=Path)
a=ap.parse_args()
q=(a.patched_kernel/'net/qrtr/af_qrtr.c').read_text()
g=(a.patched_kernel/'drivers/rpmsg/qcom_glink_native.c').read_text()
def extract(src,name):
 m=re.search(r'^(?:static\s+)?(?:int|bool|struct glink_core_rx_intent \*)\s*\n?'+name+r'\([^\n]*\n.*?^\}',src,re.M|re.S)
 if not m: raise ValueError(name)
 return m.group()
qs=['qrtr_flame_bounded_tx','qrtr_flame_lock_ep','qrtr_node_enqueue_flags']
gs=['qcom_glink_flame_tx_until','qcom_glink_flame_take_intent','qcom_glink_flame_request_intent','qcom_glink_flame_slpi_send']
consts=re.findall(r'^#define (?:QRTR_FLAME_SSC_|FLAME_SLPI_)(?:[^\n]*)',q+'\n'+g,re.M)
assert len(consts)==5,consts

fixture=(P/'fixture.c').read_text().replace('/* EXTRACT_CONSTANTS */','\n'.join(consts)).replace('/* EXTRACT_QRTR */','\n\n'.join(extract(q,n) for n in qs)).replace('/* EXTRACT_GLINK */','\n\n'.join(extract(g,n) for n in gs))
with tempfile.TemporaryDirectory(prefix='flame-glink-deadline-fixture-') as temp:
 s=Path(temp)/'fixture.c';b=Path(temp)/'fixture';s.write_text(fixture)
 subprocess.run(['cc','-std=gnu11','-O1','-g','-Wall','-Wextra','-Werror','-Wno-sign-compare','-Wno-unused-parameter','-fsanitize=address,undefined','-fno-omit-frame-pointer',str(s),'-o',str(b)],check=True)
 subprocess.run([str(b)],check=True,timeout=15)
