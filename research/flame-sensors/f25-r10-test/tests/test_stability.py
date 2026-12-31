#!/usr/bin/env python3
"""Offline tests; synthetic text fixtures only. Optional local R7/R9 logs never copied."""
import copy,importlib.util,json,sys,tempfile,time
from pathlib import Path
import unittest
R=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location("sensor_stability", R/"sensor_stability.py")
s=importlib.util.module_from_spec(spec);sys.modules["sensor_stability"]=s;spec.loader.exec_module(s)

def dump(rows, count=2, tail="\nRecent Sensor events:\n  PRIVATE_EVENT=do-not-store\n"):
    return f"Sensor Device:\nTotal {count} h/w sensors, {count} running 0 disabled clients:\n0x0000000b) active-count = 2;\nSensor List:\n"+ "\n".join(rows)+"\nFusion States:\n"+tail
def row(h,name,ty,num,flags="00000000",detail="continuous | minRate=1.00Hz | maxRate=100.00Hz | no batching | non-wakeUp |"):
    return f"0x{h:08x}) {name} | MockVendor | ver: 1 | type: {ty}({num}) | perm: n/a | flags: 0x{flags}\n\t{detail}"
A=row(11,"Synthetic accelerometer","android.sensor.accelerometer",1); B=row(21,"Synthetic magnetometer","android.sensor.magnetic_field",2)
def idtxt(halpid="300",haltick=103,sys_pid="100",sys_tick=100,slot="_b"):
    def stat(pid,tick):return str(pid)+" (mock name) S "+" ".join(["0"]*18+[str(tick)]+["0"]*10)
    lines=[
      "BOOT=00000000-1111-2222-3333-444444444444","RELEASE=6.18-test-f25-r10","UPTIME=500.00 999.00",
      "BOARD=flame","SLOT="+slot,"ENFORCING=Enforcing","BOOT_COMPLETED=1","UID=0",
      "SYS_PID="+sys_pid,"SYS_STAT="+stat(sys_pid,sys_tick),
    ]
    for k,pid,tick in (("HAL",halpid,haltick),("LISTENER","200",101),("QTI","201",102)):
        lines+= [k+"_STATE=running",k+"_INITPID="+pid,k+"_PIDOF="+pid,k+"_STAT="+stat(pid,tick)]
    lines+= ["SSC_REGISTRY_READY=1","SSC_LISTENER_REGISTERED=1","SSC_SSC_READY=1","SSC_SUID_OBSERVED=ready:r=ok,a=ok,g=ok"]
    lines+= [f"RP=remoteproc{i}:{name}:running" for i,name in enumerate(("slpi","modem","cdsp","adsp"))]
    return "\n".join(lines)+"\n"

class Test(unittest.TestCase):
    def test_table_ignores_order_activity(self):
        a=s.parse_sensor_table(dump([A,B]))
        b=s.parse_sensor_table(dump([B,A],tail="\nRecent Sensor events:\n DIFFERENT PRIVATE CLIENT\n"))
        assert a==b and "PRIVATE" not in json.dumps(a)
    def test_same_handle_diff_type_and_meta(self):
        a=s.parse_sensor_table(dump([A,B]))
        b=s.parse_sensor_table(dump([A,B.replace("ver: 1","ver: 2")]))
        assert a["sha256"]!=b["sha256"] and s.table_delta(a,b)["changed"]==["00000015"]
    def test_changed_handle(self):
        a=s.parse_sensor_table(dump([A,B]));b=s.parse_sensor_table(dump([A,B.replace("00000015","00000016",1)]))
        assert s.table_delta(a,b)["added"]==["00000016"]
        assert s.table_delta(a,b)["removed"]==["00000015"]
    def test_table_duplicates_truncated(self):
        for bad in (dump([A,A]),dump([A,B]).replace("Fusion States:",""),dump([A,B]).replace("\tcontinuous","\tunknown",1)):
            with self.assertRaises(s.Stop):s.parse_sensor_table(bad)
    def test_identity_stable_and_hal_restart(self):
        a=s.parse_snapshot(idtxt(),"6.18-test-f25-r10")
        s.same_identity(a,s.parse_snapshot(idtxt(),"6.18-test-f25-r10"))
        for changed in (idtxt(halpid="301"),idtxt(haltick=999),idtxt(sys_pid="101"),idtxt(sys_tick=999)):
            with self.assertRaises(s.Stop):s.same_identity(a,s.parse_snapshot(changed,"6.18-test-f25-r10"))
    def test_unproven_identity(self):
        for changed in (idtxt().replace("HAL_PIDOF=300","HAL_PIDOF=301"),
                        idtxt().replace("HAL_STAT=300 (mock name) S","HAL_STAT=UNREADABLE"),
                        idtxt().replace("RP=remoteproc0:slpi:running","RP=remoteproc0:slpi:offline"),
                        idtxt(slot="_a"),idtxt().replace("SSC_SUID_OBSERVED=ready:r=ok,a=ok,g=ok","SSC_SUID_OBSERVED=timeout")):
            with self.assertRaises(s.Stop):s.parse_snapshot(changed,"6.18-test-f25-r10")
    def test_applied_ssr_marker_precision(self):
        for l,k in [
            ("F DEBUG : WatchdogWaiter::WatchdogWaiter()::$_0", "ash_watchdog_ssr"),
            ("W ASH : Watchdog timed out during batch; forcing SLPI SSR","ash_watchdog_ssr"),
            ("E ASH : Error sending force crash req: -1","ash_watchdog_ssr"),
            ("F DEBUG : Abort message: 'Sensor handles changed, cannot re-enable sensors.'","handle_equivalence"),
            ("I SensorDevice : Sensor x not equivalent to previous version","handle_equivalence"),
            ("I SensorDevice : Sensor list size changed from 37 to 26","handle_equivalence"),
            ("I SensorDevice : Sensor x (handle 11) did not exist before","handle_equivalence"),
            ("F DEBUG : Cmdline: /vendor/bin/hw/android.hardware.sensors@2.0-service.multihal","multihal_native_crash"),
            ("F DEBUG : pid: 1315, name: SensorService  >>> system_server <<<","multihal_native_crash")]:
            self.assertEqual(s.classify_log(l,"crash"),k)
        self.assertEqual(s.classify_log("[ 301.23] remoteproc remoteproc0: crash detected","kernel","remoteproc0"),"slpi_ssr_or_recovery")
        for unrelated in ("E AndroidRuntime: Process: org.protonaosp.elmyra", "E AndroidRuntime: IndexOutOfBoundsException", "E AndroidRuntime: com.google.oslo"):
            self.assertIsNone(s.classify_log(unrelated,"crash"))
        self.assertIsNone(s.classify_log("[ 12.00] remoteproc remoteproc0: remote processor slpi is now up","kernel","remoteproc0"))
        self.assertIsNone(s.classify_log("[ 12.00] remoteproc remoteproc0: registered SSR subdevice for slpi","kernel","remoteproc0"))
    def test_bounded_native_children(self):
        def run(py,limit=1000,timeout=3):
            return s.capture([sys.executable,"-c",py],limit,timeout)
        good=run("import sys;sys.stdout.write('device\\n');sys.stderr.write('x');sys.exit(7)")
        self.assertEqual(good.rc,7);self.assertEqual(good.output,b"device\n");self.assertEqual(good.error_bytes,1);self.assertTrue(good.drain)
        flood=run("import sys;sys.stdout.write('x'*100000);sys.stderr.write('y'*100000)")
        self.assertEqual(flood.rc,0);self.assertEqual(len(flood.output),1000);self.assertTrue(flood.truncated);self.assertTrue(flood.drain)
        timeout=run("import time;time.sleep(10)",timeout=.15);self.assertEqual(timeout.rc,124)
    def test_guard_fixed_stage_local_nonce(self):
        class Dummy:
            base={"boot":"boot","release":"build","procs":{}}
            table={"sha256":"hash"}
        with tempfile.TemporaryDirectory() as td:
            d=Path(td);g=s.Guard(d,Dummy())
            g.status("READY");assert json.loads((d/"guard-status.json").read_text())["state"]=="READY"
            assert g.next_request() is None
            n="a"*32
            p=d/("guard-request-"+n+".json")
            s.atomic_json(p,{"nonce":n,"stage":"before-gate"})
            assert g.next_request()==(n,"before-gate")
            g.done_nonces.add(n);g.accepted.append("before-gate")
            assert g.next_request() is None
            n2="b"*32
            s.atomic_json(d/("guard-request-"+n2+".json"),{"nonce":n2,"stage":"after-core"})
            with self.assertRaises(s.Stop):g.next_request()
            s.atomic_json(d/("guard-request-"+n2+".json"),{"nonce":n2,"stage":"after-gate"})
            assert g.next_request()==(n2,"after-gate")
    def test_live_monitor(self):
        # Separate mocked process with actual live pipe and irrelevant app spam.
        m=s.Monitor([sys.executable,"-u","-c","import time;print('E AndroidRuntime: org.protonaosp.elmyra');print('W ASH : Watchdog timed out during activate; forcing SLPI SSR');time.sleep(10)"],"halpid")
        try:
            till=time.monotonic()+2
            while not m.status()["alert_counts"] and time.monotonic()<till:time.sleep(.01)
            with self.assertRaises(s.Stop):m.check()
            self.assertEqual(m.status()["alert_counts"],{"ash_watchdog_ssr":1})
            self.assertNotIn("elmyra",json.dumps(m.status()))
        finally:m.close()
        self.assertTrue(m.closed)
if __name__=="__main__":unittest.main()
