import importlib.util,sys,unittest,struct,tempfile,subprocess,shutil
from pathlib import Path
P=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location("ab",P/"Check-R15-Airbrush.py")
ab=importlib.util.module_from_spec(spec);spec.loader.exec_module(ab)
REF=(P/"r15-airbrush-reference.dtb").read_bytes()
def notes_for_test(elf):
 with Path(elf).open("rb") as f:
  h=f.read(64);shoff=struct.unpack_from("<Q",h,40)[0];esi,n,si=struct.unpack_from("<HHH",h,58)
  assert esi==64
  f.seek(shoff);s=list(struct.iter_unpack("<IIQQQQIIQQ",f.read(esi*n)))
  f.seek(s[si][4]);names=f.read(s[si][5])
  n=next(x for x in s if names[x[0]:].split(b"\0",1)[0]==b".notes")
  f.seek(n[4]);r=f.read(n[5])
 assert ab.base.valid_notes(r)==ab.NOTES
 return r
NOTES=notes_for_test(sys.argv.pop(1))
class A:
 serial="TEST"
 def __init__(self,fdt=REF,pre="preflight 0 stage=cold-electrical-precheck",root="0",modules="clear",outcome="pmic-revision-observed 0x42 and cold-restored",failed=False,changed=False):
  self.fdt=fdt;self.pre=pre;self.root=root;self.modules=modules;self.outcome=outcome;self.failed=failed;self.changed=changed;self.writes=0
 def devices(self):pass
 def epoch(self):return "00000000-1111-4222-8333-444444444444/123/"+str(1001 if self.changed and self.writes else 1000)
 def raw(self,x):return NOTES if "kernel/notes" in x else self.fdt
 def query(self,q):
  if q=="uname -r":return ab.RELEASE
  if q=="getenforce":return "Enforcing"
  if q=="getprop ro.product.device":return "flame"
  if q==ab.OWNER_QUERY:return "3-0066"
  if q.endswith("/result"):return self.outcome if self.writes else "unverified -61 stage=not-attempted"
  if q.endswith("/preflight"):return self.pre
  if q=="id -u":return self.root
  if "/sys/module" in q:return self.modules
  if "/data/local/tmp" in q:return "clear"
  if "0001:01:00.0" in q:return "not_enumerated"
  raise AssertionError(q)
 def run(self,*a,**k):
  assert len(a)==4 and a[2]=="shell" and a[3]=="printf identify-cold-once > /sys/bus/i2c/devices/3-0066/identify"
  self.writes+=1
  if self.failed:raise ab.base.Stop("write failed")
class Cases(unittest.TestCase):
 def test_status(self):
  a=A();r=ab.report(a)
  self.assertTrue(r["kernel_matches"] and r["dt"]["exact"]);self.assertFalse(r["new_hardware_test"]);self.assertEqual(a.writes,0)
 def test_preflight(self):
  a=A();r=ab.report(a,True);self.assertEqual(a.writes,0);self.assertIn("preflight 0",r["preflight"])
 def test_root_missing(self):
  a=A(root="2000");r=ab.report(a,True);self.assertTrue(r["stopped_before_pon"]);self.assertEqual(a.writes,0)
 def test_venus_excluded(self):
  a=A(modules="busy");r=ab.report(a,True,True);self.assertTrue(r["stopped_before_pon"]);self.assertEqual(a.writes,0)
 def test_actual_read(self):
  a=A();r=ab.report(a,True,True);self.assertEqual(a.writes,1);self.assertTrue(r["new_hardware_test"]);self.assertIn("0x42",r["actual_identity_result"])
 def test_quarantine(self):
  a=A(outcome="quarantined -5 stage=pon-read-rollback",failed=True);r=ab.report(a,True,True);self.assertEqual(a.writes,1);self.assertEqual(r["venussafety"],"quarantined; no Venus");self.assertFalse(r["new_hardware_test"])
 def test_cold_preflight_reject(self):
  a=A(pre="preflight -71 stage=pon-cold-config");r=ab.report(a,True,True);self.assertTrue(r["stopped_before_pon"]);self.assertEqual(a.writes,0)
 def test_epoch_changed(self):
  a=A(changed=True);r=ab.report(a,True,True);self.assertEqual(a.writes,1);self.assertEqual(r["venussafety"],"unknown; stop")
 def test_diff_private(self):
  ref=ab.reference();d={n:dict(v) for n,v in ref.items()}
  d["/"]["some-boot-property"]=b"private-value-should-never-show"
  j=ab.compare(ref,d)
  self.assertFalse(j["exact"]);self.assertEqual(j["added_known_path_property_names"],[["/","some-boot-property"]]);self.assertNotIn("private-value",str(j))
 def test_runtime_drift_blocks(self):
  with tempfile.TemporaryDirectory() as td:
   dt=Path(td)/"modified.dtb";dt.write_bytes(REF)
   subprocess.run(["fdtput","-ts",str(dt),"/","some-boot-property","private-value"],check=True)
   a=A(fdt=dt.read_bytes());r=ab.report(a,True,True)
   self.assertTrue(r["stopped_before_pon"]);self.assertEqual(a.writes,0)
   self.assertIn(["/","some-boot-property"],r["dt"]["added_known_path_property_names"])
   self.assertNotIn("private-value",str(r))
if __name__=="__main__":unittest.main()
