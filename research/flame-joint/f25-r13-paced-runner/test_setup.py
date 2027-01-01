#!/usr/bin/env python3
"""Real PowerShell process + fake adb, using only isolated temporary fixtures."""
import json,os,shutil,subprocess,sys,tempfile,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parent
ADB='''#!/usr/bin/env python3
import sys,os,json
from pathlib import Path
base=Path(__file__).parent; config=json.loads((base/"config").read_text());args=sys.argv[1:]
with (base/"calls").open("a") as f:f.write(json.dumps(args)+"\\n")
pkg="org.flame.yuvprobe.r13"; path="/data/app/~~abc/xyz/base.apk";s=base/"state";sw=s.read_text()
if args==["devices"]:print("List of devices attached\\n"+config["serial"]+"\\tdevice");sys.exit()
if args[:2]!=["-s","FLAME618"]:sys.exit(4)
tail=args[2:]
if tail==["install","-R","--user","0",str(base/"Flame-R13"/"Camera"/"FlameYuvProof.apk")]:
 if sw!="absent" or config["conflict"]:sys.exit(5)
 s.write_text("exact");print("Success");sys.exit()
if len(tail)!=2 or tail[0]!="shell":sys.exit(6)
cmd=tail[1]
if cmd=="getprop ro.product.vendor.device":print("flame")
elif cmd=="uname -r":print(config["kernel"])
elif cmd=="getprop sys.boot_completed":print("1")
elif cmd=="am get-current-user":print(config["user"])
elif cmd=="pm list packages --user 0 "+pkg: print("" if sw=="absent" else "package:"+pkg)
elif cmd=="pm path --user 0 "+pkg and sw!="absent":print("package:"+path)
elif cmd=="sha256sum "+path and sw!="absent":print(("8ad9f359a223b4746efd89861bb8e80279f3e2e832579dc6d63195fb0b7e329b" if sw=="exact" else "0"*64)+"  "+path)
elif cmd=="pm uninstall --user 0 "+pkg and sw=="exact":s.write_text("absent");print("Success")
else:sys.exit(7)
'''
class Setup(unittest.TestCase):
 def setUp(self):
    t=tempfile.TemporaryDirectory(prefix='flame multiple words ');self.addCleanup(t.cleanup);self.base=Path(t.name);self.cam=self.base/'Flame-R13/Camera';self.cam.mkdir(parents=True);self.ps=self.cam/'Setup-R13-YuvProbe.ps1';shutil.copyfile(ROOT/self.ps.name,self.ps);shutil.copyfile(self.apk,self.cam/'FlameYuvProof.apk');a=self.base/'adb.exe';a.write_text(ADB);a.chmod(0o700);self.cfg={'serial':'FLAME618','kernel':'6.18.39-4k-g3dd93d5f1d92-dirty-f25-r13-joint','user':'0','conflict':False};self.state=self.base/'state';self.state.write_text('absent')
 def go(self,mode=None,reply=''):
    (self.base/'config').write_text(json.dumps(self.cfg));self.p=subprocess.run([self.pwsh,'-NoLogo','-NoProfile','-File',str(self.ps),'-Serial','FLAME618']+(['-Mode',mode] if mode else []),input=reply,text=True,capture_output=True,timeout=30);return self.p.returncode
 def calls(self):return [json.loads(x) for x in (self.base/'calls').read_text().splitlines()]
 def writes(self):return [a for a in self.calls() if 'install' in a or any('uninstall' in v for v in a)]
 def test_default_status(self):
    self.assertEqual(self.go(),0,self.p.stderr);self.assertFalse(self.writes())
 def test_install_exact(self):
    self.assertEqual(self.go('Install'),0,self.p.stderr);self.assertEqual(self.state.read_text(),'exact');self.assertEqual(len(self.writes()),1);self.assertEqual(self.writes()[0][2:6],['install','-R','--user','0'])
 def test_installed(self):
    self.state.write_text('exact');self.assertEqual(self.go('Install'),0,self.p.stderr);self.assertFalse(self.writes())
 def test_wrong_installed(self):
    self.state.write_text('wrong');self.assertNotEqual(self.go('Install'),0);self.assertFalse(self.writes())
 def test_same_name_otheruser(self):
    self.cfg['conflict']=True;self.assertNotEqual(self.go('Install'),0);self.assertEqual(len(self.writes()),1);self.assertEqual(self.state.read_text(),'absent')
 def test_wrong_file(self):
    (self.cam/'FlameYuvProof.apk').write_bytes(b'bad');self.assertNotEqual(self.go('Install'),0);self.assertFalse(self.writes())
 def test_wrong_user(self):
    self.cfg['user']='10';self.assertNotEqual(self.go('Install'),0);self.assertFalse(self.writes())
 def test_wrong_kernel(self):
    self.cfg['kernel']='wrong';self.assertNotEqual(self.go('Install'),0);self.assertFalse(self.writes())
 def test_cancel_delete(self):
    self.state.write_text('exact');self.assertNotEqual(self.go('Remove','NO\n'),0);self.assertFalse(self.writes())
 def test_useronly_delete(self):
    self.state.write_text('exact');self.assertEqual(self.go('Remove','REMOVE-R13-YUV\n'),0,self.p.stderr);self.assertEqual(len(self.writes()),1);self.assertEqual(self.state.read_text(),'absent')
if __name__=='__main__':
 Setup.pwsh,Setup.apk=sys.argv[1:];unittest.main(argv=[sys.argv[0]],verbosity=2)
