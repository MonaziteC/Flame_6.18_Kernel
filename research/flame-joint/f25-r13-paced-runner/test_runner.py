#!/usr/bin/env python3
"""Isolated host-template tests. Never runs fastboot, ADB, or flashes a device."""
import json,subprocess,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import render_host as H
class Runner(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.w=Path(t.name)
        self.v={'base_sha256':H.R11,'bytes':H.SIZE,'target_sha256':'a'*64,'changed_blocks':4,'forward.delta.bin':{'sha256':'b'*64,'bytes':16400}}
        self.b={'ram_sha256':'c'*64,'ram_bytes':12345}
    def stage(self):
        with patch.object(H,'validate',return_value=(self.v,self.b)):
            H.build(self.original,self.w,self.w,self.w/'host',('','',''))
        return self.w/'host'
    def test_never_calls_fastboot_in_buildonly(self):
        d=self.stage()
        p=subprocess.run([self.pwsh,'-NoLogo','-NoProfile','-NonInteractive','-File',str(d/'Flash.ps1'),'-BuildOnly','-OldVendor',str(self.w/'does-not-exist.img')],capture_output=True,text=True)
        self.assertNotEqual(p.returncode,0)
        self.assertIn('Required file missing',p.stderr);self.assertIn('1-loader.img',p.stderr)
    def test_release_locks_and_startup_guards(self):
        d=self.stage();l=json.loads((d/'release-lock.json').read_bytes());self.assertEqual(l['sources']['R11']['sha256'],H.R11)
        a=subprocess.run([self.pwsh,'-NoLogo','-NoProfile','-NonInteractive','-Command',". '"+str(d/'Common.ps1').replace("'","''")+"'; $v=Get-ReleaseLock; Write-Output $v.kernel_release"],capture_output=True,text=True)
        self.assertEqual(a.returncode,0,a.stderr);self.assertIn(H.KERNEL,a.stdout)
        self.assertEqual({p.name for p in d.iterdir()},{'01-Flash-R13.cmd','02-Boot-R13.cmd','Common.ps1','Flash.ps1','Boot.ps1','Restore-R11.cmd','release-lock.json'})
        self.assertIn('vendor_b',(d/'Flash.ps1').read_text());self.assertNotIn('set_active',(d/'Flash.ps1').read_text())
        # Reject modified receipt before even getting as far as checking an image or opening USB.
        (d/'release-lock.json').write_bytes((d/'release-lock.json').read_bytes()+b' ')
        p=subprocess.run([self.pwsh,'-NoLogo','-NoProfile','-NonInteractive','-File',str(d/'Flash.ps1'),'-BuildOnly'],capture_output=True,text=True)
        self.assertNotEqual(p.returncode,0);self.assertIn('SHA256',p.stderr)
    def test_actual_validation_doesnt_accept_missing_evidence(self):
        with self.assertRaises(ValueError):
            H.build(self.original,self.w,self.w,self.w/'host',('0'*64,)*3)
        self.assertFalse((self.w/'host').exists())
if __name__=='__main__':
    if len(sys.argv)!=3:sys.exit('Usage: test_runner.py /owned/Flame-F25-R11-Joint-Codec2-Proof.zip /path/to/pwsh')
    Runner.original=Path(sys.argv[1]);Runner.pwsh=sys.argv[2];unittest.main(argv=[sys.argv[0]],verbosity=2)
