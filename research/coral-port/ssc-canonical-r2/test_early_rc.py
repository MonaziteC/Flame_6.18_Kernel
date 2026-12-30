#!/usr/bin/env python3
# Static source integration gates only; no init/service/device actions.
from pathlib import Path
p=Path(__file__).resolve().parent
seed=(p/'sensor-seed-early.rc.in').read_text()
rc=(p/'vendor.sensors.sscrpcd.rc.in').read_text()
late=(p/'late-slpi-row.patch').read_text()
worker=(p/'flame_slpi_start.c').read_text()
a,b=seed.split('on post-fs-data && ',1)
assert 'exec_start vendor.flame-sensor-seed' in a and 'start vendor.flame-slpi-start' not in a
body=b.split('\n\nservice ',1)[0].splitlines()[1:]
expect=['    setprop vendor.flame.sensor.first_hal_released 0','    start vendor.flame-slpi-start','    exec_start vendor.flame-ssc-gate','    start vendor.sensors','    exec_start vendor.flame-ssc-wait','    stop ${vendor.flame.sensor.finish_stop_service:-vendor.sensors}','    setprop vendor.flame.sensor.first_hal_released 1']
assert body==expect,(body,expect)
assert 'exec_start vendor.flame-slpi-start' not in seed+rc
assert rc.count('    start vendor.flame-slpi-late-baseline')==1
for term in ('property:vendor.flame.sensor.slpi_safe_skip=1','property:init.svc.vendor.flame-slpi-start=stopped','property:vendor.flame.sensor.first_hal_released=1'):
    assert term in rc
assert not any(x in rc+seed for x in ('restart vendor.sensors','restart vendor.sensors-hal','stop vendor.sensors-hal','write /sys/class/remoteproc','property:init.svc.ueventd'))
assert [l for l in late.splitlines() if l.startswith('-') and not l.startswith('---')]==['-    write /sys/class/remoteproc/remoteproc0/state start']
assert worker.count('write(fd,"start\\n",6)')==1 and 'SAFE_SKIP_PROP' in worker
from importlib.machinery import SourceFileLoader
spec=SourceFileLoader("retarget",str(p/"retarget-flame-slpi-genfs.py")).load_module()
h=(p/"flame_slpi_contract.h").read_text()
assert '#define SLPI_BASE "devices/platform/soc/5c00000.remoteproc/"' in h
assert '#define SLPI_RPROC SLPI_BASE "remoteproc/remoteproc0/"' in h
assert 'soc@0/5c00000.remoteproc/' not in h
for n in ("flame_slpi_start.c","flame_ssc_gate.c"):
    assert '#include "flame_slpi_contract.h"' in (p/n).read_text()
for t in ("ssc-gate-early-base.cil","early-gate.cil"):
    assert '/soc@0/5c00000.remoteproc/' not in (p/t).read_text()
assert spec.MARKER in (p/"early-gate.cil").read_text()
assert not any(x in seed+rc for x in ('/soc@0/5c00000.remoteproc/','write /sys/devices/platform/soc/5c00000.remoteproc/'))
print('PASS early exact action order; canonical platform soc; only single fixed worker write; safe-skip-only late; failure stops only new listener; no HAL restart')
