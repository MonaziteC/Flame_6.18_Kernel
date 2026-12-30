# SPDX-License-Identifier: GPL-2.0-only
"""Compile the real session helpers and fault-inject copies of built DTBs."""
from pathlib import Path
import re
import subprocess as sp
import sys
import tempfile

here = Path(__file__).resolve().parent
src = Path(sys.argv[1]).read_text()
out = Path(sys.argv[2])
with tempfile.TemporaryDirectory() as tmp:
    tmp = Path(tmp)
    c = '#include <stdint.h>\n#include <stdbool.h>\n#include <assert.h>\ntypedef uint32_t u32;\n#define BIT(n) (1u<<(n))\n'
    for key in ['LANE0_PWR_PRESENT', 'UTMI_OTG_VBUS_VALID', 'SW_SESSVLD_SEL']:
        c += re.search(r'^#define '+key+r'\s+BIT\(\d+\)', src, re.M)[0]+'\n'
    for fn in ['hs_session', 'ss_session', 'report']:
        c += re.search(r'static (?:u32|bool) dwc3_qcom_flame_'+fn+r'\(.*?\n}', src, re.S)[0]+'\n'
    c += """
int main(void) {
    u32 old = 42;
    for (int i=0; i<65536; ++i) {
        old = 1664525u*old + 1013904223u;
        for (int p=0; p<2; ++p) {
            u32 ss = dwc3_qcom_flame_ss_session(old,p);
            u32 hs = dwc3_qcom_flame_hs_session(old,p);
            assert(ss == ((old & ~BIT(24)) | (p ? BIT(24) : 0)));
            assert(hs == ((old & ~BIT(20)) | BIT(28) | (p ? BIT(20) : 0)));
        }
    }
    for (unsigned i=0; i<16; ++i) {
        bool valid=i&1, prev=i&2, fresh=i&4, present=i&8;
        bool initial = fresh || !valid;
        assert(dwc3_qcom_flame_report(valid,prev,fresh,present)
               == ((initial ? true : prev) != present));
    }
}
"""
    sp.run(['cc', '-x', 'c', '-Wall', '-Werror', '-o', tmp/'test', '-'], input=c, text=True, check=True)
    sp.run([tmp/'test'], check=True)
    print('PASS: HS/SS register masks, initial attach, detach, rebind')
    dt = tmp/'test.dtb'
    def verify(profile):
        return sp.run([sys.executable, here/'verify.py', dt, profile], capture_output=True)
    for profile, name, args in [
        ('ss', 'usb_1_qmpphy', ['-d', 'orientation-switch']),
        ('ss', 'usb_1', ['-d', 'google,flame-vbus-status']),
        ('dock', 'usb_1_dwc3', ['-d', 'usb-role-switch']),
        ('dock', 'pm8150b_typec', ['-ts', 'power-role', 'dual']),
        ('dp', 'usb_1_qmpphy', ['-d', 'mode-switch']),
        ('dp', 'mdss_dp_out', ['-tx', 'data-lanes', '0','1','2','3']),
        ('dp', 'usb_1_qmpphy_out', ['-tx', 'remote-endpoint', '0']),
    ]:
        dt.write_bytes((out/(profile+'.dtb')).read_bytes())
        verify(profile).check_returncode()
        node = sp.check_output(['fdtget', dt, '/__symbols__', name], text=True).strip()
        if name == 'pm8150b_typec':
            node += '/connector'
        sp.run(['fdtput', args[0], dt, node, *args[1:]], check=True)
        if verify(profile).returncode == 0:
            sys.exit(f'missed {args}')
    print('PASS: rejected seven broken DTBs')
