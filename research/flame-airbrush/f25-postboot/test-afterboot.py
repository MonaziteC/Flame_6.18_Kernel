#!/usr/bin/env python3
"""Run the actual Python entrypoint against an offline adb fake."""
import argparse, importlib.util, json, os, pathlib, struct, subprocess, sys, tempfile
BASE=pathlib.Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location("ab",BASE/"Check-Airbrush-AfterBoot.py")
ab=importlib.util.module_from_spec(spec);spec.loader.exec_module(ab)
def cells(*n): return struct.pack(">"+str(len(n))+"I",*n)
def sus(s):return s.encode()+b"\0"
def fixture_dtb(overrides=None):
    n={
        "/":{"compatible":b"google,floral-sm8150\0qcom,sm8150\0"},
        ab.PCIE:{"compatible":sus("qcom,pcie-sm8150"),"status":sus("disabled"),"linux,pci-domain":cells(1),
                 "iommu-map":cells(0,1,0x1e00,1,0x100,1,0x1e7e,1),
                 "perst-gpios":cells(2,2,1),"ab-ready-gpios":cells(2,10,0),
                 "ab-pmic-ready-gpios":cells(2,11,0),"ab-fw-patch-gpios":cells(2,1,0),
                 "ab-pon-gpios":cells(3,29,0),"google,abc-manual-id":b"",
                 "google,flame-abc-single-bar":b"","google,abc-profile":cells(4),"pinctrl-0":cells(8)},
        ab.PHY:{"status":sus("disabled")},
        ab.PROFILE:{"compatible":sus("google,flame-abc-b0-normal"),"status":sus("disabled"),"phandle":cells(4),"i2c-bus":cells(5)},
        ab.BUS:{"status":sus("okay"),"phandle":cells(5)},
        ab.PM:{"phandle":cells(2),"compatible":b"qcom,pm8150l-gpio\0qcom,spmi-gpio\0"},
        ab.TLMM:{"phandle":cells(3)},
        ab.SMMU:{"phandle":cells(1)},
        ab.CAMERA:{"enable-gpios":cells(3,102,0)},
        ab.TLMM+"/ab-pon":{"phandle":cells(8),"pins":sus("gpio29")},
        "/chosen":{"bootargs":sus("some private bootargs")},
    }
    if overrides:
        for (path,k),v in overrides.items():
            if v is None: n[path].pop(k,None)
            else: n.setdefault(path,{})[k]=v
    for p in list(n):
        while p!="/":
            p=p.rsplit("/",1)[0] or "/";n.setdefault(p,{})
    table=bytearray();off={}
    b=bytearray()
    def pad(): b.extend(b"\0"*((-len(b))%4))
    def node(p):
        b.extend(cells(1));b.extend(sus(p.rsplit("/",1)[-1]));pad()
        for k,v in n[p].items():
            if k not in off:
                off[k]=len(table);table.extend(sus(k))
            b.extend(cells(3,len(v),off[k]));b.extend(v);pad()
        for q in n:
            if q!="/" and (q.rsplit("/",1)[0] or "/")==p:node(q)
        b.extend(cells(2))
    node("/");b.extend(cells(9))
    return cells(0xd00dfeed,56+len(b)+len(table),56,56+len(b),40,17,16,0,len(table),len(b))+bytes(16)+b+table
DT=fixture_dtb()
NOTES=struct.pack("<3I",4,20,3)+b"GNU\0"+bytes(range(1,21))
FAKE=r'''from pathlib import Path
import json, os, sys
r=Path(os.environ["AB_FAKE"])
s=json.loads((r/"state").read_text())
def printo(v): print(v)
def change():
    (r/"state").write_text(json.dumps(s))
if sys.argv[1:]==["devices"]:
    print("List of devices attached")
    print("FLAME618\tdevice")
    if s.get("multiple"):print("OTHER\toffline")
    sys.exit(0)
assert sys.argv[1:3]==["-s","FLAME618"],sys.argv
kind,cmd=sys.argv[3:5]
with (r/"commands").open("a") as f:f.write(cmd+"\n")
if kind=="exec-out":
    if cmd=="cat /sys/firmware/fdt":sys.stdout.buffer.write((r/"dtb").read_bytes())
    elif cmd=="cat /sys/kernel/notes":sys.stdout.buffer.write((r/"notes").read_bytes())
    else:sys.exit(4)
    sys.exit(0)
assert kind=="shell"
if cmd=="getprop ro.product.device": printo(s.get("device","flame"))
elif cmd.startswith("set -e; getprop sys.boot_completed"):
    s["epochs"]=s.get("epochs",0)+1;change()
    epoch=s.get("epochs",0)
    pid="4321" if s.get("restart_at",1000)>epoch else "4322"
    print(s.get("booted","1"));print("abc12345-1234-1234-1234-123456789abc");print(pid)
    print(pid+" (system_server) S "+" ".join(["1"]*18+["13579"]+["0"]))
elif cmd=="uname -r":printo(s.get("release","6.18.39-flame-test"))
elif cmd=="getenforce":printo(s.get("selinux","Enforcing"))
elif cmd=="id -u":printo(s.get("uid","0"))
elif cmd.startswith("for p in /sys/bus/i2c/devices/"):printo(s.get("geni","ready"))
elif cmd.startswith("if [ -e /sys/bus/pci/drivers/"):printo(s.get("interface","present"))
elif cmd.startswith("if [ -e /sys/bus/pci/devices/"):printo(s.get("endpoint","absent"))
elif cmd=="cat /sys/bus/pci/drivers/flame_abc/pmic_result":printo(s.get("cached","unverified -61"))
elif cmd=="printf '%s\\n' identify-pmic-once > /sys/bus/pci/drivers/flame_abc/identify":
    s["writes"]=s.get("writes",0)+1;s["cached"]=s.get("post","observed 0x35");change()
    if s.get("failure"): sys.exit(1)
else: raise RuntimeError(cmd)
'''
# Run actual CLI through subprocess; isolate ROOT, repeat and fail closed.
def testcase(name,state=None,pin=False,bad_lock=None,bad_dt=None,bad_notes=None,legacy=False,
             expect=0,match=None,repeat=False,expected=None,no_adb=False):
    with tempfile.TemporaryDirectory() as td:
        r=pathlib.Path(td)
        p=r/"Check-Airbrush-AfterBoot.py";p.write_text((BASE/p.name).read_text())
        fake=r/"adb";fake.write_text("#!"+sys.executable+"\n"+FAKE);fake.chmod(0o700)
        (r/"state").write_text(json.dumps(state or {}));(r/"dtb").write_bytes(bad_dt if bad_dt is not None else DT);(r/"notes").write_bytes(bad_notes if bad_notes is not None else NOTES)
        lock={"airbrush_probe":{"scope":"airbrush-observation-v4","driver_built_in":True,
             "kernel_release":"6.18.39-flame-test","kernel_notes_sha256":ab.valid_notes(NOTES),"dt_gate_sha256":ab.dt_gate(DT)}}
        if bad_lock=="scope":lock["airbrush_probe"]["scope"]="pmic-identify-once-v3"
        if bad_lock=="missing":lock={}
        data=json.dumps(lock).encode();(r/"airbrush-lock.json").write_bytes(data)
        digest=ab.sha(data) if bad_lock!="hash" else "0"*64
        args=[sys.executable,str(p),"--serial","FLAME618"]
        if pin:args+=["--airbrush-lock-sha",digest]
        if legacy:args+=["--identify-pmic-once"]
        env={**os.environ,"AB_FAKE":td}
        for _ in range(2 if repeat else 1):
            x=subprocess.run(args,env=env,text=True,capture_output=True)
            st=json.loads((r/"state").read_text())
            assert x.returncode==expect and st.get("writes",0)==0,(name,x.returncode,x.stdout,x.stderr,st)
            if match is not None or expected:
                observed=json.loads(x.stdout)
                if match is not None: assert observed["candidate_pin_matches"] is match,(name,observed)
                for k,v in (expected or {}).items():
                    assert observed[k]==v,(name,k,observed[k],v)
            if no_adb: assert not (r/"commands").exists() and "epochs" not in st,(name,st)
        print("PASS "+name)
def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--dtb",type=pathlib.Path)
    args=parser.parse_args()
    if args.dtb: print("actual DTB pin",ab.dt_gate(args.dtb.read_bytes()))
    assert ab.dt_gate(DT)==ab.dt_gate(fixture_dtb({("/chosen","bootargs"):b"changed\0",
                                            ("/memory@80000000","reg"):cells(0,0x80000000,0,0x8000000)}))
    assert ab.dt_gate(DT)!=ab.dt_gate(fixture_dtb({("/soc@0/other-consumer","enable-gpios"):cells(3,29,0)}))
    for k,v in [
        ((ab.PCIE,"iommu-map"),cells(0,1,0x1e00,1,0x100,1,0x1e01,1)),
        ((ab.PCIE,"iommu-map-mask"),cells(255)),
        ((ab.PCIE,"perst-gpios"),cells(3,102,0)),
        ((ab.PCIE,"status"),b"okay\0"),
        ((ab.PROFILE,"google,expected-pmic-id"),cells(35)),
        ((ab.PCIE,"google,abc-manual-id"),None),
    ]:
        try:ab.dt_gate(fixture_dtb({k:v}));assert False,k
        except ab.Stop:pass
    for x in (DT[:18], DT[:-1], b"garbage"):
        try:ab.dt_gate(x);assert False
        except ab.Stop:pass
    print("PASS DT malformed, wiring and chosen exceptions")
    testcase("status only repeat",repeat=True)
    testcase("pinned status only repeat",pin=True,match=True,repeat=True)
    testcase("no physical CLI, even matching lock",pin=True,legacy=True,expect=2,no_adb=True)
    testcase("soft restart during status",state={"restart_at":2},expect=2)
    testcase("driver absent is reported as absent",state={"interface":"absent"},expected={"identity_interface":"absent"})
    testcase("cached physical ID is not fresh",state={"cached":"observed 0x35"},expected={"pmic_result_before":"observed 0x35","hardware_test":"not performed; physical test not authorized by this tool"})
    testcase("unexpected population read not activation",state={"endpoint":"present"},expected={"pci_endpoint":"present"})
    testcase("foreign owner at address",state={"geni":"address-owned"},expected={"geni_i2c18":"address-owned"})
    testcase("unavailable adapter",state={"geni":""},expected={"geni_i2c18":"unavailable"})
    testcase("wrong adapter",state={"geni":"wrong-driver"},expected={"geni_i2c18":"wrong-driver"})
    testcase("root not required for available reads",state={"uid":"2000"})
    testcase("SELinux report not a physical gate",state={"selinux":"Permissive"},expected={"selinux":"Permissive"})
    for state in ({"multiple":True},{"booted":"0"},{"device":"coral"}):
        testcase(str(state),state=state,expect=2)
    testcase("kernel release mismatch",state={"release":"wrong"},pin=True,match=False,expect=2)
    testcase("wrong lock digest",pin=True,bad_lock="hash",expect=2,no_adb=True)
    testcase("missing exact kernel pin",pin=True,bad_lock="missing",expect=2,no_adb=True)
    testcase("manual experimental lock scope refused",pin=True,bad_lock="scope",expect=2,no_adb=True)
    testcase("DT gate mismatch",pin=True,bad_dt=fixture_dtb({(ab.TLMM+"/ab-pon","pins"):b"gpio30\0"}),match=False,expect=2)
    testcase("added other GPIO consumer",pin=True,bad_dt=fixture_dtb({("/soc@0/other-consumer","enable-gpios"):cells(3,29,0)}),match=False,expect=2)
    testcase("kernel note mismatch",pin=True,bad_notes=NOTES[:-1]+b"\x75",match=False,expect=2)
if __name__=="__main__":main()
