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
print('PASS early exact action order; only single fixed worker write; safe-skip-only late; failure stops only new listener; no HAL restart')
