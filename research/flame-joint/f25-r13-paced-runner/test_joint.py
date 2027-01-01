#!/usr/bin/env python3
"""Actual templates and pinned payloads; simulated kernel receipts are not phone qualification."""
import argparse,hashlib,json,os,subprocess,sys,tempfile,unittest
from pathlib import Path
from types import SimpleNamespace as NS
import stage_test as S
import render_host as H
import assemble_joint as A
from joint_pins import KERNEL,CAMERA,ELF,PROOF

class Joint(unittest.TestCase):
    def setUp(self):
        d=tempfile.TemporaryDirectory();self.addCleanup(d.cleanup);d=Path(d.name)
        self.a=NS(repo=opts.repo,orig=opts.orig,c2=opts.c2,apk=opts.apk,host=d/'host',vendor=d/'vendor',kernel=d/'kernel',out=d/'tests',sync='N')
        for x in ('host','vendor','kernel'):getattr(self.a,x).mkdir()
        a=self.a
        def j(p,b):t=json.dumps(b).encode();p.write_bytes(t);return H.h(t)
        a.release_sha=j(a.host/'release-lock.json',{'status':'R13_DIAGNOSTIC_LOCKED','kernel_release':KERNEL,'sources':{'R11':{'sha256':S.R11}},'vendor':{'sha256':'1'*64}})
        t=('fixture: '+a.release_sha).encode();(a.host/'Common.ps1').write_bytes(t);a.common_sha=H.h(t)
        (a.kernel/'modules').mkdir();(a.kernel/'evidence').mkdir();rows=[]
        for n in S.MODS:
            data=('fixture nonmodule '+n).encode();(a.kernel/n).write_bytes(data);rows.append({'module':n.split('/')[-1],'magic':KERNEL+' SMP','sha256':H.h(data)})
        rows.extend({'module':'fixture%d.ko'%i,'magic':KERNEL+' SMP','sha256':'0'*64} for i in range(105))
        a.abi_sha=j(a.kernel/'evidence/r13-module-abi.json',{'release':KERNEL,'all_crc_records':5829,'modules':rows})
        a.vendor_sha=j(a.vendor/'receipt.json',{'target_sha256':'1'*64,'modified_payloads':{'/bin/flame_c2_probe':ELF,'/lib64/libcamera.so':CAMERA},'native_receipt_path':PROOF,'kernel_release_required':KERNEL})
    def test_actual_r13_inputs_and_donor_schema(self):
        a=self.a;S.build(a)
        m=json.loads((a.out/'candidate-lock.json').read_text())
        self.assertEqual(set(m),{'schema','reviewed','dt_mode','profile','kernel_release','files','vendor_payloads'})
        self.assertEqual(m['vendor_payloads']['/vendor/bin/flame_c2_probe'],ELF);self.assertEqual(m['vendor_payloads']['/vendor/lib64/libcamera.so'],CAMERA)
        self.assertEqual(m['files']['Camera/FlameYuvProof.apk'],S.APK)
        for k,dig in m['files'].items():self.assertEqual(H.sha(a.out/k),dig)
        code=(a.out/'Test-R13-Venus.ps1').read_text();self.assertIn(H.sha(a.out/'candidate-lock.json'),code);self.assertNotIn(S.OLDPROBE,code)
        self.assertIn('${Number}:',code);self.assertNotIn('$Number:',code)
        camera=(a.out/'Test-R13-Camera.ps1').read_text();self.assertIn(S.APK,camera);self.assertIn(CAMERA,camera);self.assertIn('pm path org.flame.yuvprobe.r13',camera)
        self.assertNotIn('install -r',camera);self.assertIn('no automatic installation',camera)
        for f in ('SensorGuard.ps1','SensorIntegration.ps1','Test-R13-Venus.ps1','Test-R13-Camera.ps1','C2/LocalCodec2.ps1','MotionStep.ps1','Venus/Probe-Venus.ps1'):
            script=opts.pwsh;env=dict(os.environ);env['FLAME_PS_PARSE']=str(a.out/f)
            rc=subprocess.run([str(script),'-NoProfile','-NonInteractive','-Command',"$t=$null;$e=$null;[void][System.Management.Automation.Language.Parser]::ParseFile($env:FLAME_PS_PARSE,[ref]$t,[ref]$e); if($e.Count) { $e|ForEach-Object {Write-Output $_.Message};exit 1}"],capture_output=True,text=True,env=env)
            self.assertEqual(rc.returncode,0,f+': '+rc.stdout)
    def expect_fail(self):
        with self.assertRaises((OSError,ValueError)):S.build(self.a)
        self.assertFalse(self.a.out.exists())
    def test_wrong_apk(self):self.a.apk=self.a.c2;self.expect_fail()
    def test_r12_probe_host_rejected(self):self.a.c2=opts.repo/'research/flame-venus/f25-r12-joint-host/Test-R12-Venus.ps1';self.expect_fail()
    def test_unrelated_kernel_receipt(self):self.a.abi_sha='f'*64;self.expect_fail()
    def test_original_module_not_paired(self):(self.a.kernel/S.MODS[0]).write_bytes(b'other');self.expect_fail()
    def test_unsafe_sync_value(self):self.a.sync='maybe';self.expect_fail()
    def test_wrong_actual_vendor(self):
        a=self.a;p=a.vendor/'receipt.json';j=json.loads(p.read_text());j['modified_payloads']['/bin/flame_c2_probe']=S.OLDPROBE;p.write_text(json.dumps(j));a.vendor_sha=H.sha(p);self.expect_fail()
    def test_wrong_actual_host(self):self.a.release_sha='0'*64;self.expect_fail()
if __name__=='__main__':
    p=argparse.ArgumentParser();[p.add_argument(n,type=Path) for n in ('repo','orig','c2','apk','pwsh')];opts=p.parse_args();unittest.main(argv=[sys.argv[0]],verbosity=2)
