#!/usr/bin/env python3
"""Exercise the actual observer CLI in a host-only filesystem / getprop fixture."""
import hashlib
import os
import pathlib
import subprocess
import tempfile
import unittest

P = pathlib.Path
OBSERVER = P(__file__).with_name('observe-ssc.sh')
class Fixture(unittest.TestCase):
    def setUp(self):
        f = tempfile.TemporaryDirectory()
        self.addCleanup(f.cleanup)
        self.t = t = P(f.name)
        self.p = p = t/'proc/77'
        self.s = s = t/'slpi'
        self.v = v = t/'vendor/bin'
        self.d = d = t/'dev'
        for x in (p/'fd', s/'remoteproc/remoteproc0', v, d, t/'prop', t/'proc/sys/kernel/random', t/'cmd'):
            x.mkdir(parents=True)
        gate=b'reviewed gate fixture'
        listener=b'reviewed listener fixture'
        (v/'flame_ssc_gate').write_bytes(gate)
        (v/'flame_sscrpcd').write_bytes(listener)
        script=OBSERVER.read_text()
        for x,y in [('V=/vendor','V='+str(v.parent)),('D=/dev','D='+str(d)),
                    ('P=/proc','P='+str(p.parent)),('S=/sys/devices/platform/soc/5c00000.remoteproc','S='+str(s)),
                    ('GATE=afcf34fce1c8fc354229a79f0f65448ca4d791fd8f5f151bace47b4f340b40f4','GATE='+hashlib.sha256(gate).hexdigest()),
                    ('LISTENER=417904a83448bf7a8750a93d37155a4635299bdf61967d617387c0dfa645801b','LISTENER='+hashlib.sha256(listener).hexdigest())]:
            self.assertEqual(script.count(x+'\n'),1)
            script=script.replace(x+'\n',y+'\n')
        (t/'run').write_text(script)
        (d/'fastrpc-sdsp').symlink_to('/dev/null')
        (p/'fd/5').symlink_to(d/'fastrpc-sdsp')
        (p/'fd/6').symlink_to('anon_inode:[eventfd]')
        (p/'exe').symlink_to(v/'flame_sscrpcd')
        (p/'status').write_text('Uid:\t1000 1000 1000 1000\n')
        (p/'stat').write_text('77 (flame_sscrpcd) S '+'0 '*18+'99 0\n')
        (t/'proc/sys/kernel/random/boot_id').write_text('12345678-1234-1234-1234-123456789abc\n')
        (s/'flame_slpi_crash_count').write_text('0\n')
        (s/'remoteproc/remoteproc0/name').write_text('slpi\n')
        (s/'remoteproc/remoteproc0/state').write_text('running\n')
        props={'ro.product.vendor.device':'flame','ro.boot.flame_sensor_registry':'1','sys.boot_completed':'1',
               'init.svc.vendor.sensors':'running','init.svc.vendor.sensors-hal-2-0-multihal':'running',**{'vendor.flame.sensor.'+k:v for k,v in {
                  'listener_registered':'1','registry_ready':'1','ssc_ready':'1','first_hal_started':'1',
                  'first_hal_released':'1','recovery_phase':'idle','suid_observed':'ready:r=ok,a=ok,g=ok',
                  'boot_epoch':'0','listener_epoch':'0'}.items()}}
        for k,vv in props.items():(t/'prop'/k).write_text(vv+'\n')
        self.cmd('getprop','cat "$FX/prop/$1"')
        self.cmd('getenforce','echo Enforcing')
        self.cmd('pidof','[ "$1" = flame_sscrpcd ] && echo 77')
    def cmd(self,k,text):
        f=self.t/'cmd'/k
        f.write_text('#!/bin/sh\n'+text+'\n')
        f.chmod(0o755)
    def check(self,ok,what='',args=()):
        env={**os.environ,'FX':str(self.t),'PATH':str(self.t/'cmd')+os.pathsep+os.environ['PATH']}
        r=subprocess.run(['sh',str(self.t/'run'),*args],capture_output=True,text=True,timeout=8,env=env)
        self.assertEqual(r.returncode,0 if ok else 2,(r.stdout,r.stderr))
        self.assertIn('CHRE=UNTESTED' if ok else 'HOLD: '+what,r.stdout+r.stderr)
        if not ok:self.assertNotIn('SSC_COLD_LISTENER_OBSERVED',r.stdout)
    def test_healthy(self):self.check(True)
    def test_required_args(self):self.check(False,'no actions',('--start',))
    def test_old_gate(self):(self.v/'flame_ssc_gate').write_text('old');self.check(False,'R11/R12')
    def test_old_proc(self):(self.v/'flame_sscrpcd').write_text('old');self.check(False,'R11/R12')
    def test_missing_fd(self):(self.p/'fd/5').unlink();self.check(False,'live SDSP')
    def test_missing_event(self):(self.p/'fd/6').unlink();self.check(False,'live SDSP')
    def test_no_pd(self):(self.s/'remoteproc/remoteproc0/state').write_text('offline');self.check(False,'physical SLPI')
    def test_nonzero_physical_index(self):
        (self.s/'remoteproc/remoteproc0').rename(self.s/'remoteproc/remoteproc3')
        self.check(True)
    def test_ambiguous_physical(self):
        other=self.s/'remoteproc/remoteproc3'
        other.mkdir();(other/'name').write_text('slpi');(other/'state').write_text('offline')
        self.check(False,'ambiguous physical SLPI')
    def test_unrelated_physical(self):
        (self.s/'remoteproc/remoteproc0/name').write_text('adsp')
        self.check(False,'physical SLPI')
    def test_epoch(self):(self.s/'flame_slpi_crash_count').write_text('1');self.check(False,'physical cold epoch')
    def test_missing_epoch(self):(self.s/'flame_slpi_crash_count').unlink();self.check(False,'physical cold epoch')
    def test_max_epoch(self):
        for f in (self.s/'flame_slpi_crash_count',self.t/'prop/vendor.flame.sensor.boot_epoch',self.t/'prop/vendor.flame.sensor.listener_epoch'):f.write_text('4294967295')
        self.check(True)
    def test_overflow_epoch(self):(self.s/'flame_slpi_crash_count').write_text('4294967296');self.check(False,'physical cold epoch')
    def test_wrong_uid(self):(self.p/'status').write_text('Uid: 1080 1080 1080 1080');self.check(False,'listener UID')
    def test_hal_stopped(self):(self.t/'prop/init.svc.vendor.sensors-hal-2-0-multihal').write_text('stopped');self.check(False,'cold listener')
    def test_no_hal(self):(self.t/'prop/vendor.flame.sensor.first_hal_started').unlink();self.check(False,'cold listener')
    def test_bad_suid(self):(self.t/'prop/vendor.flame.sensor.suid_observed').write_text('ready');self.check(False,'cold listener')
    def test_permissive(self):self.cmd('getenforce','echo Permissive');self.check(False,'SELinux')
    def test_two_pids(self):self.cmd('pidof','echo 77 88');self.check(False,'no single')
    def test_restart_race(self):
        self.cmd('pidof','if [ -f "$FX/once" ]; then echo "77 (flame_sscrpcd) S 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 100 0" > "$FX/proc/77/stat"; else touch "$FX/once"; fi; echo 77')
        self.check(False,'listener or boot changed')
if __name__=='__main__': unittest.main()
