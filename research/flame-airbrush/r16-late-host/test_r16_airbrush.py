"""Mock ADB with actual candidate DT and final ELF notes; no physical device."""
import importlib.util,sys,unittest,struct,tempfile,subprocess,json,time
from pathlib import Path
P=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location("ab",P/"Check-R16-Airbrush.py");ab=importlib.util.module_from_spec(spec);spec.loader.exec_module(ab)
REF=(P/"r16-airbrush-reference.dtb").read_bytes()
def notes_for_test(elf):
 with Path(elf).open("rb") as f:
  h=f.read(64);off=struct.unpack_from("<Q",h,40)[0];esi,n,si=struct.unpack_from("<HHH",h,58);assert esi==64
  f.seek(off);sections=list(struct.iter_unpack("<IIQQQQIIQQ",f.read(esi*n)))
  f.seek(sections[si][4]);names=f.read(sections[si][5])
  sec=next(x for x in sections if names[x[0]:].split(b"\0",1)[0]==b".notes")
  f.seek(sec[4]);r=f.read(sec[5])
 assert ab.base.valid_notes(r)==ab.NOTES
 return r
NOTES=notes_for_test(sys.argv.pop(1))
EPOCH="00000000-1111-4222-8333-444444444444/123/1000"
PINS="""preflight 0 stage=cold-preparation-admissible
pon rc=0 mux=0 oe=0 pull=1 drive=4 latch=0 sample=0
intb rc=0 mux=0 oe=0 pull=0 drive=2 latch=0 sample=1
perst rc=0 type=16 subtype=17 mode=0 vin=0 pull=0 dtest=0 source=0 drive=1 enable=0 status=1
ready rc=0 type=16 subtype=17 mode=0 vin=0 pull=1 dtest=0 source=0 drive=0 enable=1 status=0
fw rc=0 type=16 subtype=17 mode=0 vin=0 pull=0 dtest=0 source=0 drive=1 enable=0 status=1"""
class A:
 serial="TEST"
 def __init__(self,dt=REF,owner="absent",kind="late-fifo",root="0",modules="clear",remote="clear",pre=PINS,second=None,outcome="pmic-revision-observed 0x42 and cold-restored",post_owner="absent",changed=False,failed=False,gate="present"):
  self.dt,self.owner,self.kind,self.root,self.modules,self.remote,self.pre,self.second,self.outcome,self.post_owner,self.changed,self.failed,self.gate=dt,owner,kind,root,modules,remote,pre,second,outcome,post_owner,changed,failed,gate
  self.writes=self.snapshots=self.created=self.destroyed=0
 def devices(self):pass
 def epoch(self):return EPOCH if not(self.changed and self.writes) else EPOCH.rsplit("/",1)[0]+"/1001"
 def raw(self,q):return NOTES if "kernel/notes" in q else self.dt
 def query(self,q):
  if q=="uname -r":return ab.RELEASE
  if q=="getenforce":return "Enforcing"
  if q=="getprop ro.product.device":return "flame"
  if q=="id -u":return self.root
  if q=="sha256sum /sys/kernel/notes":return ab.NOTES+"  /sys/kernel/notes"
  if q==ab.ADAPTER_QUERY:return "3 "+self.kind+" "+(self.post_owner if self.writes else self.owner)
  if q=="cat "+ab.GATE+"/result":return self.outcome if self.writes else ab.INITIAL
  if q=="cat "+ab.GATE+"/pin_state":
   self.snapshots+=1
   return self.second if self.snapshots>1 and self.second is not None else self.pre
  if ab.GATE+"/result" in q:return self.gate
  if "/sys/module" in q:return self.modules
  if "/data/local/tmp" in q:return self.remote
  if "0001:01:00.0" in q:return "not_enumerated"
  raise AssertionError(q)
 def run(self,*args,**kw):
  assert args==("-s","TEST","shell",ab.identify_command(EPOCH))
  self.writes+=1
  self.created+=1 # simulated actual native late binding only during explicit command
  if self.post_owner=="absent":self.destroyed+=1
  if self.failed:raise ab.base.Stop("mock write failed")
class Cases(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory(prefix="r16-host-test-")
  ab.MARKER_ROOT=Path(self.tmp.name)/"AirbrushLogs"
  ab.GUARD_LOG_ROOT=Path(self.tmp.name)/"VenusLogs"
  self.guard=ab.GUARD_LOG_ROOT/"R16-Joint-Awake-20270101-123456-123abc"/"sensor-guard"/"guard-status.json"
  self.guard.parent.mkdir(parents=True)
  self.put_guard()
 def put_guard(self,**over):
  state={"state":"READY","reason":"","host_epoch_ms":time.time_ns()//1000000,
   "boot":EPOCH.split("/")[0],"release":ab.RELEASE,"uid":"0","slot":"_b",
   "system_server":{"pid":"123","start_ticks":1000},
   "table_sha256":"e13bbd34dc14c6645b3168eb2a170f3b7c5a5843bc98d6e8774531c8d81a3cd4",
   "window_complete":True,"active_observed_ms":420005,"sleep_pause_nonce":"",
   "accepted_stages":["before-airbrush"],"planned_stages":["before-airbrush","after-airbrush"],
   "plan_mode":"SA","plan_bound":True,"encoder_mask_bound":False,"encoder_raw":0,"encoder_admitted":0}
  state.update(over);self.guard.write_text(json.dumps(state))
 def tearDown(self):self.tmp.cleanup()
 def call(self,a,expected=EPOCH):return ab.report(a,True,True,expected,self.guard)
 def assert_blocked(self,a):
  r=self.call(a);self.assertTrue(r.get("stopped_before_pon"));self.assertEqual(a.writes,0)
 def test_exact_native_parent_shell_topology(self):
  # Actual shell query body against fake sysfs. No ADB/real sysfs.
  with tempfile.TemporaryDirectory() as d:
   fake=Path(d)/"sys";bus=fake/"bus/i2c/devices";bus.mkdir(parents=True)
   node=fake/"firmware/devicetree/base"/ab.base.BUS.lstrip("/");node.mkdir(parents=True)
   ownernode=node/"s2mpg01-id@66";ownernode.mkdir()
   pdrv=fake/"bus/platform/drivers/geni_i2c";pdrv.mkdir(parents=True)
   idrv=fake/"bus/i2c/drivers/flame_abc_cold_id";idrv.mkdir(parents=True)
   ctrl=fake/"devices/platform/real-se18";adapt=ctrl/"i2c-3";adapt.mkdir(parents=True)
   (ctrl/"of_node").symlink_to(node);(ctrl/"driver").symlink_to(pdrv);(ctrl/"subsystem").symlink_to(fake/"bus/platform")
   (adapt/"of_node").symlink_to(node);(adapt/"name").write_text("Geni-I2C Flame late FIFO\n")
   (bus/"i2c-3").symlink_to(adapt)
   cmd=ab.ADAPTER_QUERY.replace("/sys/",str(fake)+"/")
   def query():return subprocess.check_output(["sh","-c",cmd],text=True).strip()
   self.assertEqual(query(),"3 late-fifo absent")
   client=adapt/"3-0066";client.mkdir();(client/"of_node").symlink_to(ownernode);(client/"driver").symlink_to(idrv);(bus/"3-0066").symlink_to(client)
   self.assertEqual(query(),"3 late-fifo bound")
   (client/"driver").unlink();self.assertEqual(query(),"3 late-fifo unbound")
   (client/"of_node").unlink();(client/"of_node").symlink_to(node);self.assertEqual(query(),"3 late-fifo foreign")
   (bus/"3-0066").unlink();self.assertEqual(query(),"3 late-fifo absent")
   (adapt/"name").write_text("Geni-I2C\n");self.assertEqual(query(),"3 not-fifo absent")
   (ctrl/"driver").unlink();wrong=fake/"bus/platform/drivers/other";wrong.mkdir();(ctrl/"driver").symlink_to(wrong);self.assertEqual(query(),"wrong-driver")
 def test_boot_no_bound_client_valid(self):
  a=A();r=ab.report(a);self.assertTrue(r["kernel_matches"]);self.assertEqual(r["cold_i2c_owner"],"absent");self.assertEqual((a.created,a.writes,a.snapshots),(0,0,0))
 def test_passive_plan_no_binding(self):
  a=A();r=ab.report(a,True);self.assertEqual(r["preflight"],ab.PASS);self.assertEqual((a.created,a.writes),(0,0));self.assertEqual(len(r["pin_state"]),5)
 def test_explicit_transient_create_destroy(self):
  a=A();r=self.call(a);self.assertTrue(r["new_hardware_test"]);self.assertEqual(r["post_owner"],"absent");self.assertEqual((a.created,a.destroyed,a.writes),(1,1,1));self.assertEqual(len(list(ab.MARKER_ROOT.glob("*.identify-attempted"))),1)
  # Host retains exclusive marker even if an interrupted earlier send
  # appears initially unspent on a subsequent status query.
  self.assert_blocked(A())
 def test_missing_expected_epoch(self):
  a=A();r=self.call(a,None);self.assertTrue(r["stopped_before_pon"]);self.assertEqual(a.writes,0)
 def test_live_guard_invalid_missing_stale_wrong_stage(self):
  for change in ({"state":"STOP","reason":"sensor issue"},{"host_epoch_ms":0},{"host_epoch_ms":time.time_ns()//1000000+100000},{"boot":"wrong"},{"system_server":{"pid":"123","start_ticks":999}},{"window_complete":False},{"active_observed_ms":419999},{"sleep_pause_nonce":"unexpected"},{"accepted_stages":[]},{"plan_mode":"SD"},{"encoder_mask_bound":True}):
   self.put_guard(**change);self.assert_blocked(A())
  self.put_guard();(self.guard.parent/"guard-cancel.json").write_text("{}");self.assert_blocked(A())
  (self.guard.parent/"guard-cancel.json").unlink();self.guard.unlink();self.assert_blocked(A())
 def test_live_guard_stop_during_preflight_and_after_marker(self):
  case=self
  class DuringPlan(A):
   def query(self,q):
    ret=super().query(q)
    if q=="cat "+ab.GATE+"/pin_state" and self.snapshots==2:case.put_guard(state="STOP",reason="changed")
    return ret
  self.assert_blocked(DuringPlan())
  self.assertFalse(ab.MARKER_ROOT.exists())
  self.put_guard()
  class AfterMarker(A):
   def query(self,q):
    if q=="sha256sum /sys/kernel/notes" and ab.MARKER_ROOT.exists():case.put_guard(state="STOP",reason="changed after marker")
    return super().query(q)
  self.assert_blocked(AfterMarker())
  self.assertEqual(len(list(ab.MARKER_ROOT.glob("*.identify-attempted"))),1)
 def test_live_guard_actual_encoder_plan_prefix(self):
  self.put_guard(plan_mode="SADEP",plan_bound=False,
   planned_stages=["before-airbrush","after-airbrush","before-gate","after-gate","after-core"])
  self.assertTrue(self.call(A())["new_hardware_test"])
 def test_wrong_owner_capability(self):
  for own in ("bound","foreign","unbound"):self.assert_blocked(A(owner=own))
  self.assert_blocked(A(kind="not-fifo"));self.assert_blocked(A(gate="unavailable"))
 def test_root_and_venus_guards(self):
  self.assert_blocked(A(root="2000"));self.assert_blocked(A(modules="busy"));self.assert_blocked(A(remote="busy"))
 def test_plan_fail(self):
  self.assert_blocked(A(pre=PINS.replace(ab.PASS,"preflight -71 stage=pon-cold-plan")))
  self.assert_blocked(A(pre=PINS.replace("pon rc=0","pon rc=-5")))
  self.assert_blocked(A(pre=PINS.replace("latch=0 sample=0","latch=1 sample=0",1)))
  self.assert_blocked(A(second=PINS.replace("drive=4","drive=5",1)))
 def test_nonmeaningful_status_drift(self):
  a=A(second=PINS.replace("drive=2 latch=0 sample=1","drive=2 latch=0 sample=0",1).replace("enable=0 status=1","enable=0 status=0",1))
  self.assertTrue(self.call(a)["new_hardware_test"])
 def test_quarantine(self):
  a=A(outcome="quarantined -5 stage=original-state-restore-failed",post_owner="bound",failed=True)
  r=self.call(a);self.assertFalse(r["new_hardware_test"]);self.assertEqual(r["venussafety"],"quarantined; no Venus");self.assertEqual((a.created,a.destroyed,a.writes),(1,0,1))
 def test_reboot_after_marker_before_write(self):
  class MarkerReboot(A):
   def epoch(self):
    return EPOCH.rsplit("/",1)[0]+"/1001" if ab.MARKER_ROOT.exists() else EPOCH
  a=MarkerReboot();r=self.call(a)
  self.assertTrue(r["stopped_before_pon"]);self.assertEqual(a.writes,0)
  self.assertEqual(len(list(ab.MARKER_ROOT.glob("*.identify-attempted"))),1)
 def test_real_remote_dispatch_shell_and_negative_states(self):
  # Exact actual shell body, fake proc/sys + audited stand-in commands.
  # No ADB, no real GPIO or sysfs path, no physical action.
  import os,re
  with tempfile.TemporaryDirectory() as d:
   root=Path(d);fproc=root/"proc";fsys=root/"sys";fb=root/"bin";fb.mkdir()
   uuid=fproc/"sys/kernel/random/boot_id";uuid.parent.mkdir(parents=True)
   stat=fproc/"123/stat";stat.parent.mkdir()
   notep=fsys/"kernel/notes";notep.parent.mkdir(parents=True)
   gate=fsys/"kernel/flame_abc_cold";gate.mkdir()
   modules=fsys/"module";modules.mkdir()
   target=gate/"identify";result=gate/"result"
   script='''#!/bin/sh
case "${0##*/}" in
  id) printf '%s\n' "${FAKE_ROOT:-0}" ;;
  getenforce) printf '%s\n' "${FAKE_ENFORCE:-Enforcing}" ;;
  uname) printf '%s\n' "${FAKE_RELEASE:-@REL@}" ;;
  pidof) printf '%s\n' "${FAKE_PID:-123}" ;;
  getprop) case "$1" in
   ro.product.device) echo flame ;;
   ro.hardware) echo sm8150 ;;
   ro.boot.slot_suffix) printf '%s\n' "${FAKE_SLOT:-_b}" ;;
   sys.boot_completed) echo 1 ;;
   *) exit 2 ;;
  esac ;;
  dumpsys) case "$3" in
   power) printf ' mWakefulness=%s\n mWakefulnessChanging=%s\n' "${FAKE_WAKE:-Awake}" "${FAKE_CHANGE:-false}" ;;
   window) printf ' inputRestricted=%s\n' "${FAKE_LOCK:-false}" ;;
   *) exit 2 ;;
  esac ;;
  *) exit 2 ;;
esac
'''.replace("@REL@",ab.RELEASE)
   for c in ("id","getenforce","uname","pidof","getprop","dumpsys"):
    p=fb/c;p.write_text(script);p.chmod(0o700)
   cmd=re.sub(r"/(proc|sys)/",lambda m:str(fproc if m[1]=="proc" else fsys)+"/",ab.identify_command(EPOCH))
   self.assertEqual(cmd.count("printf identify-cold-once > "),1)
   def run(changes=None,bad_boot=False,bad_ticks=False,bad_notes=False,busy=False,bad_result=False):
    uuid.write_text(("00000000-1111-4222-8333-444444444445" if bad_boot else EPOCH.split("/")[0])+"\n")
    fields=["123","(system_server)","S"]+["0"]*18+["1001" if bad_ticks else "1000"]
    stat.write_text(" ".join(fields)+"\n")
    notep.write_bytes(b"bad" if bad_notes else NOTES)
    result.write_text(("unverified -5 stage=prior-run" if bad_result else ab.INITIAL)+"\n")
    curr=modules/"venus_dec"
    if curr.exists():curr.rmdir()
    if busy:curr.mkdir()
    target.write_text("not-requested")
    env=dict(os.environ,PATH=str(fb)+":"+os.environ["PATH"])
    env.update(changes or {})
    rc=subprocess.run(["sh","-c",cmd],env=env,check=False,capture_output=True).returncode
    return rc,target.read_text()
   self.assertEqual(run(),(0,"identify-cold-once"))
   for change in ({"FAKE_ROOT":"2000"},{"FAKE_ENFORCE":"Permissive"},{"FAKE_PID":"124"},{"FAKE_SLOT":"_a"},{"FAKE_WAKE":"Dozing"},{"FAKE_CHANGE":"true"},{"FAKE_LOCK":"true"}):
    rc,val=run(change);self.assertNotEqual(rc,0);self.assertEqual(val,"not-requested")
   for neg in ("bad_boot","bad_ticks","bad_notes","busy","bad_result"):
    rc,val=run(**{neg:True});self.assertNotEqual(rc,0);self.assertEqual(val,"not-requested")
 def test_reboot_in_final_transport_gap(self):
  class TransportReboot(A):
   def run(self,*args,**kwargs):
    self.asserted=args[-1]
    # New-boot shell rejects the old UUID; no native request.
    self.reconnected=True
    raise ab.base.Stop("mock in-shell boot guard failed")
   def epoch(self):return EPOCH.replace("444444444444","444444444445") if getattr(self,"reconnected",False) else EPOCH
  a=TransportReboot();r=self.call(a)
  self.assertEqual(a.writes,0);self.assertEqual(r["venussafety"],"unknown; stop")
  self.assertIn(EPOCH.split("/")[0],a.asserted)
  self.assertEqual(len(list(ab.MARKER_ROOT.glob("*.identify-attempted"))),1)
 def test_success_requires_destroyed_client(self):
  a=A(post_owner="bound");r=self.call(a);self.assertFalse(r["new_hardware_test"]);self.assertEqual(r["venussafety"],"unknown; stop")
 def test_unknown_epoch_post_attempt(self):
  a=A(changed=True);r=self.call(a);self.assertEqual(a.writes,1);self.assertEqual(r["venussafety"],"unknown; stop")
 def test_transport_uncertain_but_actual_proof(self):
  a=A(failed=True);r=self.call(a);self.assertFalse(r["write_returned_success"]);self.assertTrue(r["new_hardware_test"]);self.assertEqual(r["post_owner"],"absent")
 def test_no_retroactive_identity_without_proof(self):
  a=A(outcome=ab.INITIAL,failed=True);r=self.call(a);self.assertFalse(r["new_hardware_test"]);self.assertEqual(r["venussafety"],"unknown; stop")
 def test_unverified_clean_not_joint_qual(self):
  a=A(outcome="unverified -110 stage=pon-read-rollback",failed=True);r=self.call(a);self.assertFalse(r["new_hardware_test"]);self.assertIn("not qualified",r["venussafety"])
 def test_serial_only_and_no_serial_value(self):
  with tempfile.TemporaryDirectory() as td:
   d=Path(td)/"candidate.dtb";d.write_bytes(REF)
   subprocess.run(["fdtput","-ts",str(d),"/","serial-number","TEST-SERIAL-DO-NOT-LOG"],check=True)
   a=A(dt=d.read_bytes());r=self.call(a);self.assertTrue(r["new_hardware_test"]);self.assertFalse(r["dt"]["exact"]);self.assertTrue(r["dt"]["approved_exact_after_root_serial_only"]);self.assertNotIn("TEST-SERIAL",str(r))
   ref=ab.reference();self.assertEqual(r["dt"]["canonical_fingerprint"],ab.compare(ref,ref)["canonical_fingerprint"])
 def test_serial_plus_change_fails(self):
  with tempfile.TemporaryDirectory() as td:
   d=Path(td)/"candidate.dtb";d.write_bytes(REF)
   subprocess.run(["fdtput","-ts",str(d),"/","serial-number","TEST-SERIAL-DO-NOT-LOG"],check=True)
   subprocess.run(["fdtput","-ts",str(d),"/","other-property","private-value"],check=True)
   a=A(dt=d.read_bytes());self.assert_blocked(a)
 def test_malformed_or_child_serial(self):
  ref=ab.reference()
  for node,val in [("/",b"bad"),("/",b"spaces invalid\x00"),(ab.base.BUS,b"TEST\x00")]:
   d={n:dict(v) for n,v in ref.items()};d[node]["serial-number"]=val
   self.assertFalse(ab.compare(ref,d)["approved_exact_after_root_serial_only"])
 def test_actual_notes_permission_diagnosis(self):
  class Denied(A):
   def query(self,q):
    if q=="sha256sum /sys/kernel/notes":raise ab.base.Stop("remote permission denied")
    return super().query(q)
  with self.assertRaisesRegex(ab.base.Stop,"root required"):self.call(Denied())
if __name__=="__main__":unittest.main()
