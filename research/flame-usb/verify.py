# SPDX-License-Identifier: GPL-2.0-only
"""Inspect the actual compiled tree, including each graph edge in both directions."""
import subprocess as sp
import sys

dtb, profile = sys.argv[1:]
if profile not in ('ss', 'dock', 'dp'):
    sys.exit("Expected ss, dock or dp")

def get(node, key, fmt='s'):
    return sp.check_output(['fdtget', '-t', fmt, dtb, node, key], text=True).strip()

def expect(node, key, value, fmt='s'):
    actual = get(node, key, fmt)
    if actual != value:
        sys.exit(f'{node} {key}: got {actual!r}, expected {value!r}')

def prop(node, key, present):
    keys = sp.check_output(['fdtget', '-p', dtb, node], text=True).split()
    if (key in keys) != present:
        sys.exit(f'{node} {key}: expected present={present}')

def label(name):
    return get('/__symbols__', name)

def handle(node):
    return get(node, 'phandle', 'x')

def edge(a, b):
    a, b = label(a), label(b)
    expect(a, 'remote-endpoint', handle(b), 'x')
    expect(b, 'remote-endpoint', handle(a), 'x')

dual = profile != 'ss'
dp = profile == 'dp'
usb, core, phy = map(label, ['usb_1', 'usb_1_dwc3', 'usb_1_qmpphy'])
conn = label('pm8150b_typec') + '/connector'
for node in (usb, phy, label('usb_1_hsphy'), label('pm8150b_typec')):
    expect(node, 'status', 'okay')
prop(usb, 'qcom,select-utmi-as-pipe-clk', False)
prop(usb, 'google,flame-vbus-status', not dual)
if not dual:
    provider = label('flame_usbin_status')
    expect(usb, 'google,flame-vbus-status', handle(provider), 'x')
    expect(provider, 'compatible', 'google,flame-pm8150b-usbin-status')
    expect(provider, 'reg', '1300', 'x')
expect(core, 'maximum-speed', 'super-speed')
expect(core, 'dr_mode', 'otg' if dual else 'peripheral')
prop(core, 'usb-role-switch', dual)
prop(core, 'role-switch-default-mode', dual)
expect(core, 'phy-names', 'usb2-phy usb3-phy')
expect(core, 'phys', handle(label('usb_1_hsphy'))+' '+handle(phy)+' 0', 'x')
for key in ('orientation-switch', 'mode-switch'):
    prop(phy, key, True)
for rail, name in [('phy', 'vreg_l3c_1p2'), ('pll', 'vreg_l5a_0p88')]:
    expect(phy, 'vdda-'+rail+'-supply', handle(label(name)), 'x')
edge('usb_1_dwc3_ss', 'usb_1_qmpphy_usb_ss_in')
edge('usb_1_qmpphy_out', 'flame_ss_conn')
expect(conn, 'power-role', 'sink')
expect(conn, 'data-role', 'dual' if dual else 'device')
expect(conn, 'sink-pdos', ('601912c' if dual else '401912c')+' 2d0dc', 'x')
for key in ('source-pdos', 'try-power-role'):
    prop(conn, key, False)
if dual:
    expect(core, 'role-switch-default-mode', 'peripheral')
    edge('usb_1_dwc3_hs', 'flame_hs_conn')
else:
    prop(label('usb_1_dwc3_hs'), 'remote-endpoint', False)
expect(label('mdss_dp'), 'status', 'okay' if dp else 'disabled')
children = sp.check_output(['fdtget', '-l', dtb, conn], text=True).split()
if ('altmodes' in children) != dp:
    sys.exit('Unexpected DP advertisement')
if dp:
    edge('mdss_dp_out', 'usb_1_qmpphy_dp_in')
    expect(label('mdss_dp'), 'phys', handle(phy)+' 1', 'x')
    expect(label('mdss_dp_out'), 'data-lanes', '0 1', 'x')
    expect(conn+'/altmodes/displayport', 'svid', 'ff01', 'hx')
    expect(conn+'/altmodes/displayport', 'vdo', '846', 'x')
print(profile, 'verified', dtb)
