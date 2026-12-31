#!/usr/bin/env python3
"""Read-only host qualification for Flame's actual R7-pattern SSC/sensor stack.
No adb root/unroot, push, write, property changes, QMI requests, or module loads.
Run only in an independently authorized diagnostic boot. No PASS is permanent.
"""
from __future__ import annotations
import argparse
import collections
import dataclasses
import hashlib
import json
from pathlib import Path
import re
import os
import subprocess
import threading
import time
import typing

SERIAL = re.compile(r"^[A-Za-z0-9_.:-]{1,100}$")
RELEASE = re.compile(r"^[A-Za-z0-9._+-]{1,140}$")
BOOT = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")
PID = re.compile(r"^[1-9][0-9]{0,9}$")
ROW = re.compile(r"^\s*0x([0-9a-fA-F]{8})\)\s*(.*?)\s*\|\s*(.*?)\s*\|\s*ver:\s*(-?\d+)\s*\|\s*type:\s*(.*?)\((-?\d+)\)\s*\|\s*perm:\s*(.*?)\s*\|\s*flags:\s*0x([0-9a-fA-F]{8})\s*$")
SERVICES = {
    "hal": ("vendor.sensors-hal-2-0-multihal", "android.hardware.sensors@2.0-service.multihal"),
    "listener": ("vendor.sensors", "flame_sscrpcd"),
    "qti": ("vendor.sensors.qti", "sensors.qti"),
}
BASELINE_HARDWARE_COUNT = 37
BASELINE_TOTAL_COUNT = 45
BASELINE_RAW = {
    "0000000b": 1, "00000015": 2, "00000029": 4,
    "00000033": 5, "0000003d": 6, "00000052": 8,
    "0000008d": 14, "000000a1": 16, "0000015f": 35,
}
# Pin derived only from R7's genuinely observed static inventory, not its
# active client list, event values, timestamps or a reconstructed sensor list.
R7_TABLE_SHA256 = "d3f570e4e72fdf345d765457ca307977312e8964f48832bf8ebd36541c3c861c"
TARGET_TAGS = [
    "ASH:V", "libash:V", "sensors:V", "sensors.ssc.so:V", "SensorService:V",
    "SensorDevice:V", "HalProxy:V", "FlameSscReady:V", "FlameSensorListener:V",
    "QCCI:V", "SensorHAL:V", "*:S",
]
# Definite stability breakers. Keep ordinary initialization/normal sensor
# logging out. In particular Elmyra/Oslo Java app crashes are not system_server.
LOG_ALERTS = (
    ("ash_watchdog_ssr", re.compile(r"Watchdog timed out during .*forcing SLPI SSR|Forcing SLPI crash with reason code|WatchdogWaiter::WatchdogWaiter|\bASH\s*:.*(?:5 seconds until crash|Error sending force crash req)", re.I)),
    ("handle_equivalence", re.compile(r"Sensor handles changed, cannot re-enable sensors|Sensor list size changed from \d+ to \d+|Sensor .* not equivalent to previous version|Sensor .* \(handle -?\d+\) did not exist before", re.I)),
    ("sensor_hal_reconnect", re.compile(r"SensorDevice::reconnect\(|SensorService::handleDeviceReconnection\(|(?:sensor|HalProxy).{0,80}(?:HAL died|HAL death|halDied|serviceDied|HAL disconnected|HAL reconnect(?:ing|ed))", re.I)),
    ("multihal_native_crash", re.compile(r"(?:\bCmdline:|\bExecutable:|Fatal signal)\s*.*(?:android\.hardware\.sensors@2\.0-service\.multihal|sensors@2\.0-ser\b)|\bname:\s*SensorService\s*>>>\s*system_server\s*<<<", re.I)),
)
class Stop(RuntimeError):
    """Unproven/unstable is a stop, never a request for elevated permissions."""
    def __init__(self, code: str, detail: str = ""):
        self.code = code
        self.detail = detail[:400]
        super().__init__(code + (": " + self.detail if self.detail else ""))

def require(condition: bool, code: str, detail: str = "") -> None:
    if not condition:
        raise Stop(code, detail)

def norm(s: str) -> str:
    return " ".join(s.split())

def parse_sensor_table(text: str) -> dict:
    """Parse only the actual static R7/Android sensorservice table.
    Never interpret Recent Sensor events, active client lines, or fusion values.
    Reorder by handle because SensorDevice::sensorHandlesChanged compares handles
    independent of vector order. Fail if the table is incomplete or unknown.
    """
    lines = text.splitlines()
    count = [re.search(r"\bTotal\s+(\d+)\s+h/w sensors,", l) for l in lines]
    count = [int(x.group(1)) for x in count if x]
    require(len(count) == 1, "MISSING_OR_DUP_HW_COUNT")
    start = [i for i,l in enumerate(lines) if l.strip() == "Sensor List:"]
    require(len(start) == 1, "MISSING_OR_DUP_SENSOR_LIST")
    end = next((i for i in range(start[0]+1,len(lines)) if lines[i].strip()=="Fusion States:"),None)
    require(end is not None, "TRUNCATED_SENSOR_LIST")
    rows = {}
    curr = None
    for l in lines[start[0]+1:end]:
        if not l.strip(): continue
        x = ROW.fullmatch(l)
        if x:
            h,name,vendor,version,stype,type_no,perm,flags=x.groups()
            h=h.lower()
            require(h not in rows, "DUPLICATE_SENSOR_HANDLE", h)
            require(bool(name and vendor and stype), "MALFORMED_SENSOR_ROW", h)
            curr={"handle":h,"name":norm(name),"vendor":norm(vendor),"version":int(version),
                  "type":norm(stype),"type_num":int(type_no),"permission":norm(perm),
                  "flags":flags.lower(),"details":[]}
            rows[h]=curr
            continue
        # The observed table uses one mode/rate/FIFO/wake status row and
        # optionally a static shared-memory/rate-level capability row.
        require(curr is not None and l[:1].isspace(), "UNRECOGNIZED_SENSOR_TABLE_LINE")
        d=norm(l)
        require(bool(re.match(r"^(?:continuous|on-change|one-shot|special-trigger)\s*\||^highest rate level\s*=",d)), "UNKNOWN_STATIC_DETAIL")
        curr["details"].append(d)
    require(len(rows)>0 and all(1<=len(v["details"])<=2 for v in rows.values()), "INCOMPLETE_STATIC_SENSOR_DETAILS")
    canon={"hardware_count":count[0],"rows":[rows[k] for k in sorted(rows)]}
    canon["sha256"]=table_digest(canon)
    return canon

def table_digest(table: dict) -> str:
    d={k:table[k] for k in ("hardware_count","rows")}
    return hashlib.sha256(json.dumps(d,sort_keys=True,separators=(",",":"),ensure_ascii=True).encode("ascii")).hexdigest()

def require_r7(table: dict) -> None:
    require(table["hardware_count"] == BASELINE_HARDWARE_COUNT,"HARDWARE_SENSOR_COUNT_DIFF",str(table["hardware_count"]))
    require(len(table["rows"]) == BASELINE_TOTAL_COUNT,"FRAMEWORK_SENSOR_COUNT_DIFF",str(len(table["rows"])))
    m={r["handle"]:r["type_num"] for r in table["rows"]}
    require(all(m.get(h)==t for h,t in BASELINE_RAW.items()),"ORDINARY_PHYSICAL_SENSOR_HANDLE_DIFF")
    require(table["sha256"]==R7_TABLE_SHA256,"REVIEWED_R7_TABLE_FINGERPRINT_DIFF",table["sha256"])

def table_delta(old:dict,new:dict)->dict:
    a={r["handle"]:r for r in old["rows"]};b={r["handle"]:r for r in new["rows"]}
    return {"added":sorted(b.keys()-a.keys()),"removed":sorted(a.keys()-b.keys()),
            "changed":sorted(h for h in a.keys()&b.keys() if a[h]!=b[h]),
            "old_hardware_count":old["hardware_count"],"new_hardware_count":new["hardware_count"]}

def classify_log(line:str,kind:str,slpi_id:str="") -> typing.Optional[str]:
    if kind=="kernel":
        # Scope fatal/recovery to actual SLPI identity or a named sensor DSP.
        # Ignore normal initial bring-up and unrelated app/remoteproc noise.
        scoped = bool(re.search(r"\b(?:slpi|sdsp|flame_ssc|flame-sensor)\b",line,re.I) or
                      (slpi_id and re.search(r"\b"+re.escape(slpi_id)+r"\b",line)))
        if scoped and re.search(r"crash(?:ed| detected)|fatal|forc(?:e|ing).{0,60}SSR|SSR.{0,60}(?:restart|recover|crash|fatal|shutdown|down)|subsystem restart(?:ing|ed| request)|recover(?:ing|ed|y started)|remote processor .* stopped|shutdown (?:request|complete)|watchdog.{0,30}(?:bite|timeout|timed out)|PDR.*(?:down|restart)",line,re.I):
            return "slpi_ssr_or_recovery"
        if re.search(r"kernel panic|watchdog.{0,80}(?:bite|fatal)|BUG:\s*unable to handle kernel",line,re.I):
            return "kernel_fatal"
        return None
    for name,pattern in LOG_ALERTS:
        if pattern.search(line):return name
    return None

def process_start(stat:str,pid:str)->int:
    # /proc/pid/stat field 2 is parenthesized comm, potentially contains spaces
    # or right parens; find the last right paren, then field22 = index19.
    p=stat.find("(");q=stat.rfind(")")
    require(p>0 and q>p and stat[:p].strip()==pid,"PROC_STAT_PID_MISMATCH")
    f=stat[q+1:].strip().split()
    require(len(f)>=20 and len(f[0])==1 and f[0] not in ("Z","X","x") and f[19].isdigit(),"PROC_STAT_INCOMPLETE")
    ts=int(f[19]);require(ts>0,"PROC_STARTTIME_ZERO")
    return ts

def shquote_internal(s:str)->str:
    # Only compile-time known process names and properties are passed here.
    require(bool(re.fullmatch(r"[A-Za-z0-9_.@+-]+",s)),"INTERNAL_BAD_TOKEN")
    return s

def snapshot_command()->str:
    cmds=[
      "printf BOOT=; cat /proc/sys/kernel/random/boot_id",
      "printf RELEASE=; uname -r","printf UPTIME=; cat /proc/uptime",
      "printf BOARD=; getprop ro.product.vendor.device","printf SLOT=; getprop ro.boot.slot_suffix",
      "printf ENFORCING=; getenforce","printf BOOT_COMPLETED=; getprop sys.boot_completed",
      "printf UID=; id -u",
      "printf SYS_PID=; pidof system_server",
      "p=$(pidof system_server); case $p in ''|*[!0-9]*) ;; *) printf SYS_STAT=; cat /proc/$p/stat 2>/dev/null || echo UNREADABLE;; esac",
    ]
    for k,(svc,proc) in SERVICES.items():
        svc=shquote_internal(svc);proc=shquote_internal(proc);u=k.upper()
        cmds += [
          f"printf {u}_STATE=; getprop init.svc.{svc}",
          f"printf {u}_INITPID=; getprop init.svc_debug_pid.{svc}",
          f"printf {u}_PIDOF=; pidof {proc} || echo",
          f"i=$(getprop init.svc_debug_pid.{svc}); p=$(pidof {proc}); if [ -n \"$i\" ]; then p=$i; fi; case $p in ''|*[!0-9]*) ;; *) printf {u}_STAT=; cat /proc/$p/stat 2>/dev/null || echo UNREADABLE;; esac",
        ]
    for k in ("registry_ready","listener_registered","ssc_ready","suid_observed"):
        cmds.append(f"printf SSC_{k.upper()}=; getprop vendor.flame.sensor.{k}")
    cmds.append("for r in /sys/class/remoteproc/remoteproc*; do [ -r $r/name ] && [ -r $r/state ] || continue; echo RP=${r##*/}:$(cat $r/name):$(cat $r/state); done")
    return "; ".join(cmds)

def parse_snapshot(text:str,expected_release:str)->dict:
    kv={};rps={}
    for l in text.splitlines():
        if not l.strip():continue
        require("=" in l,"BAD_IDENTITY_LINE")
        k,v=l.split("=",1);v=v.strip()
        if k=="RP":
            parts=v.split(":");require(len(parts)==3 and re.fullmatch(r"remoteproc\d+",parts[0]),"BAD_REMOTEPROC_ROW")
            rid,n,st=parts;require(n not in rps,"DUP_REMOTEPROC",n);rps[n]={"id":rid,"state":st}
        else:
            require(k not in kv,"DUP_IDENTITY_FIELD",k);kv[k]=v
    need=("BOOT","RELEASE","UPTIME","BOARD","SLOT","ENFORCING","BOOT_COMPLETED","UID","SYS_PID","SYS_STAT")
    require(all(k in kv for k in need),"INCOMPLETE_IDENTITY_FIELDS")
    require(bool(BOOT.fullmatch(kv["BOOT"])),"INVALID_BOOT_ID")
    require(kv["RELEASE"]==expected_release,"WRONG_KERNEL_RELEASE",kv["RELEASE"])
    require(kv["BOARD"]=="flame" and kv["SLOT"] in ("b","_b"),"WRONG_FLAME_OR_SLOT")
    require(kv["ENFORCING"]=="Enforcing" and kv["BOOT_COMPLETED"]=="1","UNSTABLE_ANDROID_OR_POLICY")
    require(kv["UID"] in ("0","2000"),"UNEXPECTED_ADB_UID")
    require(bool(PID.fullmatch(kv["SYS_PID"])),"SYSTEM_SERVER_PID_UNPROVEN")
    procs={"system_server":{"pid":kv["SYS_PID"],"start_ticks":process_start(kv["SYS_STAT"],kv["SYS_PID"])}}
    for k in SERVICES:
        u=k.upper();f=lambda s:kv.get(u+"_"+s,"")
        require(f("STATE")=="running","SERVICE_NOT_RUNNING",k)
        a,b=f("INITPID"),f("PIDOF")
        require(bool(a or b),"SERVICE_PID_UNPROVEN",k)
        require(not a or PID.fullmatch(a),"BAD_INIT_PID",k)
        require(not b or PID.fullmatch(b),"BAD_PIDOF",k)
        require(not (a and b) or a==b,"SERVICE_PID_RACE",k)
        pid=a or b
        require(bool(f("STAT")) and f("STAT")!="UNREADABLE","PROC_STARTTIME_UNPROVEN",k)
        procs[k]={"pid":pid,"start_ticks":process_start(f("STAT"),pid)}
    require(set(rps)=={"slpi","modem","cdsp","adsp"} and all(r["state"]=="running" for r in rps.values()),"FOUR_REMOTEPROCS_UNPROVEN")
    require(len({r["id"] for r in rps.values()})==4,"DUP_REMOTEPROC_INDEX")
    for k in ("REGISTRY_READY","LISTENER_REGISTERED","SSC_READY"):
        require(kv.get("SSC_"+k)=="1","SSC_GATE_NOT_READY",k)
    require(kv.get("SSC_SUID_OBSERVED")=="ready:r=ok,a=ok,g=ok","SSC_SUID_NOT_READY")
    try:uptime=float(kv["UPTIME"].split()[0])
    except (ValueError,IndexError):raise Stop("BAD_UPTIME")
    require(0<uptime<1e9,"BAD_UPTIME")
    return {"boot":kv["BOOT"],"release":kv["RELEASE"],"uid":kv["UID"],"slot":kv["SLOT"],
            "uptime":uptime,"procs":procs,"remoteprocs":rps,"ssc":True}

def same_identity(base:dict,now:dict)->None:
    for k in ("boot","release","uid","slot","procs","remoteprocs","ssc"):
        if base[k]!=now[k]:
            if k=="procs":changed=[x for x in base[k] if base[k][x]!=now[k].get(x)]
            else:changed=[k]
            raise Stop("IDENTITY_CHANGED",",".join(changed))
    require(now["uptime"]>=base["uptime"],"UPTIME_REGRESSED")

@dataclasses.dataclass
class Capture:
    rc:int
    output:bytes
    truncated:bool
    drain:bool
    error_bytes:int

def popen(argv:list[str])->subprocess.Popen:
    env=dict(os.environ);env.pop("ANDROID_SERIAL",None)
    return subprocess.Popen(argv,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE,
        shell=False,env=env,bufsize=0,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))

def capture(argv:list[str],limit:int,timeout:float)->Capture:
    """Bound host memory and wall time. Drain both local child pipes.
    Kill only that host adb child on timeout; no device kill or restart."""
    p=popen(argv);out=bytearray();counts=[0,0];read_errors=[]
    def pump(pipe,i):
        try:
            while True:
                b=os.read(pipe.fileno(),4096)
                if not b:break
                counts[i]+=len(b)
                if i==0 and len(out)<limit:out.extend(b[:limit-len(out)])
        except (OSError,ValueError):read_errors.append(i)
    threads=[threading.Thread(target=pump,args=(p.stdout,0),daemon=True),
             threading.Thread(target=pump,args=(p.stderr,1),daemon=True)]
    for t in threads:t.start()
    try:rc=p.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        try:p.kill();p.wait(timeout=2)
        except (OSError,subprocess.TimeoutExpired):pass
        rc=124
    for t in threads:t.join(timeout=1)
    drain=not any(t.is_alive() for t in threads) and not read_errors
    for stream in (p.stdout,p.stderr):
        try:stream.close()
        except OSError:pass
    return Capture(int(rc),bytes(out),counts[0]>limit,drain,counts[1])

class Monitor:
    """Targeted live line classifier, bounded relevant evidence. No raw log saved."""
    def __init__(self,argv:list[str],kind:str,slpi_id:str=""):
        self.kind=kind;self.slpi_id=slpi_id
        self.p=popen(argv);self.lock=threading.Lock()
        self.seen=0;self.err_bytes=0;self.error=None;self.alert_counts=collections.Counter()
        self.first=[];self.tail=collections.deque(maxlen=60);self.closed=False;self.was_alive_at_stop=False
        self.th=threading.Thread(target=self._read,daemon=True);self.eh=threading.Thread(target=self._err,daemon=True)
        self.th.start();self.eh.start()
    def _err(self):
        try:
            while True:
                b=os.read(self.p.stderr.fileno(),4096)
                if not b:break
                with self.lock:self.err_bytes+=len(b)
        except OSError:
            with self.lock:self.error="stderr"
    def _line(self,b:bytes):
        l=b.decode("utf-8","replace").strip()
        with self.lock:
            self.seen+=1
            alert=classify_log(l,self.kind,self.slpi_id)
            if alert:
                self.alert_counts[alert]+=1
                row={"category":alert,"line":l[:420]}
                if len(self.first)<12:self.first.append(row)
                else:self.tail.append(row)
    def _read(self):
        line=bytearray();overflow=False
        try:
            while True:
                b=os.read(self.p.stdout.fileno(),4096)
                if not b:break
                for x in b:
                    if x==10:
                        if not overflow:self._line(bytes(line))
                        line.clear();overflow=False
                    elif not overflow:
                        if len(line)>=8192:
                            overflow=True
                            with self.lock:self.error="oversize_line"
                        else:line.append(x)
            if line and not overflow:self._line(bytes(line))
        except OSError:
            with self.lock:self.error="stdout"
    def status(self)->dict:
        with self.lock:
            return {"kind":self.kind,"lines_seen":self.seen,"stderr_bytes":self.err_bytes,"error":self.error,
                    "alert_counts":dict(self.alert_counts),"first_alerts":list(self.first),"last_alerts":list(self.tail),
                    "alive": self.p.poll() is None}
    def check(self,need_output=False):
        x=self.status()
        require(x["alive"] and not x["error"] and x["stderr_bytes"]==0,"LIVE_COLLECTOR_UNPROVEN",self.kind)
        if need_output:require(x["lines_seen"]>0,"KERNEL_STREAM_EMPTY")
        require(not x["alert_counts"],"SENSOR_OR_KERNEL_BREAKER",self.kind+":"+",".join(x["alert_counts"]))
    def close(self):
        # Only host child. No adb kill-server or device signal.
        self.was_alive_at_stop=self.p.poll() is None
        if self.was_alive_at_stop:
            try:self.p.kill();self.p.wait(timeout=2)
            except (OSError,subprocess.TimeoutExpired):pass
        self.th.join(timeout=1);self.eh.join(timeout=1)
        for stream in (self.p.stdout,self.p.stderr):
            try:stream.close()
            except OSError:pass
        self.closed=not self.th.is_alive() and not self.eh.is_alive()

class Session:
    def __init__(self,adb:str,serial:str,release:str):
        self.args=[adb,"-s",serial];self.release=release
        self.base=None;self.table=None;self.monitors=[];self.samples=[]
        self.bad_delta=None
    def cmd(self,args:list[str],name:str,cap=8192,timeout=8)->str:
        x=capture(self.args+args,cap,timeout)
        require(x.rc==0 and x.drain and not x.truncated and x.error_bytes==0,"READ_ONLY_ADB_UNPROVEN",f"{name} rc={x.rc} truncated={x.truncated} drain={x.drain}")
        return x.output.decode("utf-8","replace")
    def identity(self)->dict:
        return parse_snapshot(self.cmd(["shell",snapshot_command()],"identity",32768,10),self.release)
    def sensor_table(self)->dict:
        # Actual dumpsys itself is read-only; host holds finite bytes in RAM,
        # parses only static descriptors then discards raw dump/event/client data.
        return parse_sensor_table(self.cmd(["shell","dumpsys","-t","4","sensorservice"],"sensorservice",262144,8))
    def start(self):
        require(self.cmd(["get-state"],"get-state").strip()=="device","ADB_OFFLINE")
        self.base=self.identity()
        halpid=self.base["procs"]["hal"]["pid"]
        sid=self.base["remoteprocs"]["slpi"]["id"]
        # Targeted logs: tags and actual current HAL process, plus crash markers.
        # -T 1 may contain one retained message; an observed definite sensor crash
        # is intentional fail-closed, never assumed to be unrelated history.
        for kind,args in [
            ("tags",["logcat","-b","main","-b","system","-T","1","-v","threadtime"]+TARGET_TAGS),
            ("halpid",["logcat","-b","main","-b","system","-T","1","-v","threadtime","--pid="+halpid]),
            ("crash",["logcat","-b","crash","-T","1","-v","threadtime","DEBUG:V","libc:F","*:S"]),
            ("kernel",["shell","dmesg","-w"]),
        ]:self.monitors.append(Monitor(self.args+args,kind,sid))
        time.sleep(1.2);self.check_logs()
        pre=self.identity();same_identity(self.base,pre)
        self.table=self.sensor_table();require_r7(self.table)
        post=self.identity();same_identity(self.base,post);self.check_logs()
        self.samples.append({"uptime":post["uptime"],"identity_same":True,"table_sha256":self.table["sha256"]})
    def check_logs(self):
        for m in self.monitors:m.check(need_output=m.kind=="kernel")
    def poll(self,table=False):
        self.check_logs();now=self.identity();same_identity(self.base,now)
        record={"uptime":now["uptime"],"identity_same":True,"table_sha256":None}
        if table:
            t=self.sensor_table()
            if t["sha256"]!=self.table["sha256"]:
                self.bad_delta=table_delta(self.table,t)
                raise Stop("SAME_BOOT_SENSOR_TABLE_CHANGED",t["sha256"])
            require_r7(t)
            now=self.identity();same_identity(self.base,now)
            record["table_sha256"]=t["sha256"];record["uptime"]=now["uptime"]
        self.check_logs();self.samples.append(record)
        return now
    def close(self):
        for m in self.monitors:m.close()

GUARD_STAGES=("before-gate","after-gate","after-core","after-decoder","after-native")
NONCE=re.compile(r"^[a-f0-9]{32}$")

def atomic_json(path:Path,obj:dict)->None:
    tmp=path.with_name(path.name+".tmp")
    tmp.write_text(json.dumps(obj,separators=(",",":"),ensure_ascii=True)+"\n",encoding="utf-8")
    os.replace(tmp,path)

def small_json(path:Path)->dict:
    # Parent and guard share a new host-only directory. Only fixed files and
    # bounded request schemas are read; request cannot generate adb commands.
    require(path.is_file() and path.stat().st_size<=512,"BAD_PARENT_GUARD_FILE")
    try:obj=json.loads(path.read_text(encoding="utf-8"))
    except (ValueError,OSError):raise Stop("MALFORMED_PARENT_GUARD_FILE")
    require(isinstance(obj,dict),"BAD_PARENT_GUARD_FILE")
    return obj

class Guard:
    """Optional local parent handshake keeps exact same live observation alive.
    It never executes a camera, gate, core, decoder or other requested action.
    Parent should only proceed on a fresh matching response AND live child.
    """
    def __init__(self,directory:Path,session:Session):
        self.directory=directory;self.session=session
        self.done_nonces=set();self.accepted=[]
    def record(self,state:str,reason:str="")->dict:
        base=self.session.base or {}
        table=self.session.table or {}
        procs=base.get("procs",{})
        return {"state":state,"reason":reason,"host_epoch_ms":int(time.time()*1000),
                "boot":base.get("boot"),"release":base.get("release"),"uid":base.get("uid"),
                "slot":base.get("slot"),"system_server":procs.get("system_server"),
                "hal":procs.get("hal"),"table_sha256":table.get("sha256"),
                "accepted_stages":list(self.accepted)}
    def status(self,state:str,reason:str=""):
        atomic_json(self.directory/"guard-status.json", self.record(state,reason))
    def next_request(self):
        entries=sorted(self.directory.glob("guard-request-*.json"))
        require(len(entries)<=len(GUARD_STAGES),"EXTRA_GUARD_REQUESTS")
        pending=[]
        for f in entries:
            nonce=f.name[len("guard-request-"):-len(".json")]
            require(bool(NONCE.fullmatch(nonce)),"BAD_GUARD_NONCE")
            if nonce not in self.done_nonces:pending.append((nonce,f))
        require(len(pending)<=1,"CONCURRENT_GUARD_REQUESTS")
        if not pending:return None
        require(len(self.accepted)<len(GUARD_STAGES),"EXTRA_GUARD_REQUESTS")
        nonce,f=pending[0];obj=small_json(f)
        expect=GUARD_STAGES[len(self.accepted)]
        require(set(obj)=={"nonce","stage"} and obj["nonce"]==nonce and obj["stage"]==expect,
                "GUARD_STAGE_OR_NONCE_MISMATCH",expect)
        return nonce,expect
    def run_ready(self):
        self.status("READY")
        deadline=time.monotonic()+300
        next_poll=time.monotonic()+5;next_table=time.monotonic()+20
        while time.monotonic()<deadline:
            if (self.directory/"guard-cancel.json").exists():raise Stop("PARENT_CANCELLED")
            if (self.directory/"guard-complete.json").exists():
                require(tuple(self.accepted)==GUARD_STAGES,"PREMATURE_GUARD_COMPLETE")
                self.session.poll(True);self.status("FINALIZING")
                return
            req=self.next_request()
            if req:
                nonce,stage=req
                # Fresh table+PID/starttime+current live alerts, not stale PASS.
                self.session.poll(True)
                self.done_nonces.add(nonce);self.accepted.append(stage)
                response=self.record("READY");response.update(nonce=nonce,stage=stage)
                atomic_json(self.directory/("guard-response-"+nonce+".json"),response)
                self.status("READY");next_poll=time.monotonic()+5;next_table=time.monotonic()+20
            elif time.monotonic()>=next_poll:
                table=time.monotonic()>=next_table
                self.session.poll(table)
                self.status("READY");next_poll=time.monotonic()+5
                if table:next_table=time.monotonic()+20
            else:
                self.session.check_logs();time.sleep(.25)
        raise Stop("GUARD_PARENT_DEADLINE")

def main()->int:
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--adb",required=True,help="path to existing authorized adb executable")
    ap.add_argument("--serial",required=True)
    ap.add_argument("--kernel-release",required=True,help="independently reviewed exact expected boot kernel")
    ap.add_argument("--duration",type=int,default=420,choices=range(360,901),metavar="360..900")
    ap.add_argument("--output-dir",type=Path,required=True,help="new LOCAL empty evidence directory")
    ap.add_argument("--reviewed-read-only",action="store_true",required=True)
    ap.add_argument("--guard",action="store_true",help="keep the same local read-only monitor alive through parent one-shot stage handshake")
    a=ap.parse_args()
    require(SERIAL.fullmatch(a.serial) is not None and RELEASE.fullmatch(a.kernel_release) is not None,"BAD_ARGUMENT")
    a.output_dir.mkdir(parents=True,exist_ok=False)
    s=Session(a.adb,a.serial,a.kernel_release)
    guard=Guard(a.output_dir,s) if a.guard else None
    result={"status":"STOP","reason":"not_started","duration_requested":a.duration,
            "scope":"read-only observation, no gate/module/root/active sensor request"}
    started=time.monotonic()
    try:
        s.start();begin=time.monotonic();end=begin+a.duration;next_table=begin+20;polls=0
        if guard:guard.status("OBSERVING")
        while time.monotonic()<end:
            # Bounded 5s idle, identity every poll. Full static table every 20s.
            time.sleep(min(5,max(0,end-time.monotonic())))
            table=time.monotonic()>=next_table
            now=s.poll(table)
            if table:next_table=time.monotonic()+20
            polls+=1
            if guard:
                require(not (a.output_dir/"guard-cancel.json").exists(),"PARENT_CANCELLED")
                guard.status("OBSERVING")
        final=s.poll(True)
        require(final["uptime"]>=300 and time.monotonic()-begin>=a.duration,"OBSERVATION_WINDOW_INCOMPLETE")
        require(sum(x["table_sha256"] is not None for x in s.samples)>=12 and polls>=40,"INSUFFICIENT_SNAPSHOT_COVERAGE")
        result.update(status="PASS_OBSERVED_SENSOR_STABILITY",reason="window_complete",observation_seconds=round(time.monotonic()-begin,2))
        if guard:guard.run_ready()
    except Stop as e:result.update(status="STOP",reason=e.code,detail=e.detail)
    except KeyboardInterrupt:result.update(status="STOP",reason="user_cancelled")
    except (OSError,ValueError,subprocess.SubprocessError) as e:result.update(status="STOP",reason=type(e).__name__)
    finally:
        # Last live check before deliberate shutdown. Never claim PASS on
        # missing/incomplete log drains.
        if result["status"].startswith("PASS"):
            try:s.check_logs()
            except Stop as e:result.update(status="STOP",reason=e.code,detail=e.detail)
        s.close()
        result["monitors"]=[dict(m.status(),closed=m.closed,was_alive_at_stop=m.was_alive_at_stop) for m in s.monitors]
        if result["status"].startswith("PASS") and any(not m.closed or not m.was_alive_at_stop or m.error or m.err_bytes or m.alert_counts for m in s.monitors):
            result.update(status="STOP",reason="FINAL_LIVE_DRAIN_UNPROVEN")
        result.update(elapsed_seconds=round(time.monotonic()-started,2),initial_identity=s.base,
                      initial_table_sha256=s.table["sha256"] if s.table else None,
                      expected_r7_sha256=R7_TABLE_SHA256,table_delta=s.bad_delta,samples=s.samples)
        if guard:
            guard.status("DONE" if result["status"].startswith("PASS") else "STOP",result["reason"])
        path=a.output_dir/"sensor-stability.json"
        path.write_text(json.dumps(result,indent=2,ensure_ascii=True)+"\n",encoding="utf-8")
    print(result["status"],result["reason"],path)
    return 0 if result["status"].startswith("PASS") else 4

if __name__=="__main__":
    raise SystemExit(main())
