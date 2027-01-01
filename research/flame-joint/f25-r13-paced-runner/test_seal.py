#!/usr/bin/env python3
"""Exercise final archive layout with explicitly mocked kernel/host provenance. Never device evidence."""
import json,os,subprocess,sys,tempfile,unittest,zipfile
from pathlib import Path
from types import SimpleNamespace as N
from unittest.mock import patch
import seal_kit as S
class Seal(unittest.TestCase):
 def setUp(self):
    t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.r=r=Path(t.name);self.a=a=N(dest=r/'private.zip',stage=r/'stage',vendor=r/'vendor',kbuild=r/'kbuild',stock_repack=r/'stock',r11_zip=r/'old.zip',early=r/'early',repo=r/'repo',c2=r/'helper',apk=r/'app',airbrush=r/'air',abi_sha='',boot_sha='')
    for n in ('stage','vendor','kbuild','airbrush'):getattr(a,n).mkdir()
    (a.stage/'kit').mkdir();(a.stage/'evidence').mkdir();elf=a.kbuild/'vmlinux';elf.write_bytes(b'not-a-kernel');abi={'vmlinux_sha256':S.H.sha(elf)}
    def j(f,obj):f.write_text(json.dumps(obj));return S.H.sha(f)
    a.abi_sha=j(a.stage/'evidence/r13-module-abi.json',abi)
    self.pub={'repo':'unused'};self.ram=b'not-an-image';self.loader=b'not-a-loader';self.dt=b'not-a-dtb';self.hop=b'not-a-forward';self.rev=b'not-an-inverse';self.receipt=b'not-a-receipt'
    for p,b in [(a.stage/'kit/1-loader.img',self.loader),(a.stage/'kit/2-ram.img',self.ram),(a.stage/'direct.candidate.dtb',self.dt),(a.vendor/'forward.delta.bin',self.hop),(a.vendor/'inverse.delta.bin',self.rev),(a.vendor/'receipt.json',self.receipt),(a.vendor/'private.img',b'do-not-package'),(a.airbrush/'Check-Airbrush-AfterBoot.cmd',b'fake-cmd'),(a.airbrush/'Check-Airbrush-AfterBoot.py',b'fake-py')]:p.write_bytes(b)
    self.boot={'lock':{'all_module_abi_receipt_sha256':a.abi_sha,'vmlinux_sha256':abi['vmlinux_sha256']},'ram_sha256':S.H.h(self.ram)};a.boot_sha=j(a.stage/'kit/REPACK-VERIFICATION.json',self.boot)
 def go(self,mismatch=False):
    a=self.a
    def host(z,stage,vendor,out,pins):
        out.mkdir();names=('01-Flash-R13.cmd','02-Boot-R13.cmd','Restore-R11.cmd','Common.ps1','Flash.ps1','Boot.ps1','release-lock.json')
        for n in names:(out/n).write_bytes(b'fixture')
        (out/'Common.ps1').write_text(('forward.delta.bin' if mismatch else 'r11-to-r13.delta.bin')+' '+S.FWD)
        (out/'release-lock.json').write_text(json.dumps({'vendor':{'sha256':S.R13},'kit':{'2-ram.img':{'sha256':self.boot['ram_sha256']}}}));(out/'private.txt').write_text('omit')
    def tests(q):
        q.out.mkdir();(q.out/'camera.bin').write_bytes(b'nop');(q.out/'candidate-lock.json').write_text(json.dumps({'files':{'camera.bin':S.H.h(b'nop')}}));(q.out/'Test-R13-Venus.ps1').write_bytes(b'fixture');(q.out/'signing.key').write_bytes(b'never include')
    class MockParser:
        @staticmethod
        def validate_lock(*_):pass
        @staticmethod
        def verify_pair(*_):return self.boot
    air={p.name:S.H.sha(p) for p in a.airbrush.iterdir()}
    fake_pin=json.dumps({'airbrush_probe':{'scope':'airbrush-observation-v4','kernel_release':S.H.KERNEL}}).encode()
    with patch.multiple(S,FWD=S.H.h(self.hop),REV=S.H.h(self.rev),RCP=S.H.h(self.receipt),AIR=air),patch.object(S.H,'LOADER',S.H.h(self.loader)),patch.object(S.H,'build',host),patch.object(S.T,'build',tests),patch.multiple(S.B,DT=S.H.h(self.dt),load_parser=lambda _:MockParser(),openbase=lambda *_:N(header=b''),make_inputs=lambda *_:N(lock=self.boot['lock'],image=b'flame_csid_frame_sync')),patch.object(S.subprocess,'run',return_value=N(stdout=fake_pin)):
        return S.seal(a)
 def test_zip_whitelist(self):
    v=self.go();self.assertTrue(v['pair_untested_on_phone']);self.assertGreater(v['members'],15)
    with zipfile.ZipFile(self.a.dest) as z:
     n=z.namelist();self.assertTrue(all(s.startswith('Flame-R13/') for s in n));self.assertIn('Flame-R13/r11-to-r13.delta.bin',n);self.assertIn('Flame-R13/r13-to-r11.delta.bin',n)
     self.assertFalse(any('private.' in s or '.key' in s for s in n));self.assertTrue(all(not s.endswith('.img') or s.endswith(('/1-loader.img','/2-ram.img')) for s in n))
     m=z.read('Flame-R13/SHA256SUMS').decode().splitlines();self.assertEqual(len(m),len(n)-1);self.assertTrue(all(S.H.h(z.read(S.ZIPPREFIX+x.split('  ',1)[1]))==x.split('  ',1)[0] for x in m))
 def test_bad_delta_filename(self):
    with self.assertRaises(ValueError):self.go(mismatch=True)
    self.assertFalse(self.a.dest.exists())
 def test_missing_kmi_receipt(self):
    (self.a.stage/'evidence/r13-module-abi.json').unlink()
    with self.assertRaises(ValueError):self.go()
    self.assertFalse(self.a.dest.exists())
if __name__=='__main__':unittest.main(verbosity=2)
