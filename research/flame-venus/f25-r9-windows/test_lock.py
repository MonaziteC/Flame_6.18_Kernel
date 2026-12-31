#!/usr/bin/env python3
"""Synthetic lock checks plus read-only verification of real vendor delta and script boundaries.
No PowerShell runtime, phone or final release artifact used by these tests.
"""
import json,pathlib,tempfile,unittest
from unittest.mock import patch
import finalize_lock as F
HERE=pathlib.Path(__file__).resolve().parent
class Tests(unittest.TestCase):
    def test_manifest(self):
        m=F.manifest('6.18.39-f25-r9-synthetic','a'*64,512)
        self.assertEqual(m['status'],'R9_DIAGNOSTIC_LOCKED')
        self.assertEqual(m['vendor']['sha256'],F.VENDOR)
        t=json.loads((HERE/'release-lock.template.json').read_text())
        self.assertEqual(t['vendor'],m['vendor'])
        self.assertEqual(t['sources'],m['sources'])
        self.assertEqual(t['kit']['1-loader.img'],m['kit']['1-loader.img'])
        for k,h,n in [('6.18-f25-r7','a'*64,1),('f25-r9 bad','a'*64,1),('f25-r9',F.OLD_RAM,1),('f25-r9','0'*64,1),('f25-r9','x'*64,1),('f25-r9','a'*64,0),('f25-r9','a'*64,268435457)]:
            with self.subTest(k=k,h=h,n=n):
                with self.assertRaises(ValueError):F.manifest(k,h,n)
    def test_prepare_synthetic(self):
        with tempfile.TemporaryDirectory(prefix='flame-r9-lock-tiny-') as d:
            p=pathlib.Path(d)
            for n in ('Common.ps1','Flash.ps1','Boot.ps1','01-Flash-R9.cmd','02-Boot-R9.cmd','Restore-R7.cmd','Restore-R8.cmd'):
                (p/n).write_text(F.ANCHOR if n=='Common.ps1' else 'synthetic')
            with patch.object(F,'exact') as e: # exact-file checks separately tested against real inputs
                common,lp,raw,new=F.prepare(p,'6.18-f25-r9-synthetic','a'*64,12)
                self.assertEqual(e.call_count,4)
                self.assertEqual(common.read_text(),F.ANCHOR)
                self.assertFalse(lp.exists())
                self.assertEqual(new,F.h(raw).encode())
                (p/'release-lock.json').write_text('already exists')
                with self.assertRaises(ValueError):F.prepare(p,'f25-r9','a'*64,12)
                (p/'release-lock.json').unlink()
                (p/'Common.ps1').write_text(F.ANCHOR+F.ANCHOR)
                with self.assertRaises(ValueError):F.prepare(p,'f25-r9','a'*64,12)
                (p/'Common.ps1').write_text(F.ANCHOR)
                (p/'Boot.ps1').unlink()
                with self.assertRaises(ValueError):F.prepare(p,'f25-r9','a'*64,12)
    def test_actual_inputs_and_static_scope(self):
        ad=json.loads((HERE.parent/'f25-r9-vendor2/result/audit.json').read_text())
        self.assertEqual(ad['target_sha256'],F.VENDOR)
        c=(HERE/'Common.ps1').read_text();fl=(HERE/'Flash.ps1').read_text();bo=(HERE/'Boot.ps1').read_text()
        self.assertEqual(c.count(F.ANCHOR),1)
        self.assertIn('UNFINALIZED R9 source template',c)
        self.assertIn("Confirm-Variable $Device 'current-slot' 'a'",c)
        self.assertIn("Confirm-Variable $Device 'is-userspace' 'yes'",c)
        self.assertIn("Confirm-Variable $Device 'is-logical:vendor_b' 'yes'",c)
        self.assertIn("Confirm-Variable $Device 'current-slot' 'b'",c)
        self.assertIn("Confirm-Variable $Device 'is-userspace' 'no'",c)
        self.assertEqual(fl.count("'flash','vendor_b'"),1)
        self.assertNotIn("'flash',",c+bo)
        self.assertNotIn("'set_active',",c+fl+bo)
        self.assertEqual(bo.count("'boot',"),2)
        self.assertLess(fl.index('$lock=Get-ReleaseLock'),fl.index('Set-FastbootTool'))
        self.assertLess(bo.index('$lock=Get-ReleaseLock'),bo.index('Set-FastbootTool'))
        for r in ad['deltas']:
            key='R7' if r['source']==F.B['R7'][0] else 'R8'
            s,h,n,cnt=F.B[key]
            self.assertEqual((r['source'],r['sha256'],r['bytes'],r['records']),(s,h,n,cnt))
            self.assertIn(h,c);self.assertIn(s,c)
            F.exact(HERE.parent/'f25-r9-vendor2/result'/f'{key.lower()}-to-r9.delta.bin',h,n)
        F.exact(HERE.parent/'f25-r7-build/release/kit/1-loader.img',F.LOADER,610304)
        with self.assertRaises(ValueError):F.exact(HERE.parent/'f25-r7-build/release/kit/1-loader.img','0'*64,610304)
if __name__=='__main__':unittest.main(verbosity=2)
