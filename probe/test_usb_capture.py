#!/usr/bin/env python3
"""Host regression for the exact Android shell bodies shipped to Windows (no device/adb)."""
from pathlib import Path
import os, re, subprocess, unittest
D = Path(__file__).resolve().parent
RUN = "b7e3630a-c574-4d36-9055-b084324a12f3"
OTHER = "00a0000a-0001-0002-0003-000000000003"
def body(file):
    s = (D / file).read_text()
    return re.search(r"(?ms)^\s*\$body=@'\n(.*?)\n'@$", s).group(1).replace("@RUN@", RUN)
PRE = r'''
cat() { printf '%s\n' "$ID"; }
getenforce() { printf '%s\n' "$POLICY"; }
getprop() { case "$1" in ro.product.device) echo "$DEVICE";; sys.boot_completed) echo "$BOOT";;
vendor.sys.listeners.registered) printf '%s\n' "$LISTENERS"; return "$PROP_RC";;
hwservicemanager.ready) echo "$HW_READY";;
init.svc.surfaceflinger) echo "$SF";; init.svc.zygote) echo running;; init.svc.bootanim) echo stopped;; esac; }
command() { [ "$*" = '-v /system/bin/flame-v18-hidl-list' ] && [ "$KM_PRESENT" = 1 ]; }
timeout() {
  [ "$*" = '-s KILL 1 /system/bin/flame-v18-hidl-list' ] || return 125
  printf '%s\n' "$KM_LIST"
  return "$KM_RC"
}
service() {
    if [ "$2" = android.system.keystore2.IKeystoreService/default ]; then
        printf '%s\n' "$KS"; return "$KS_RC"
    fi
    echo "$IPC"
}
cmd() { echo "$HOME_COMPONENT"; }
dumpsys() {
  case "$1" in activity) printf '%s\n' "$ACT";; window) printf '%s\n' "$WIN";; dropbox) printf '%s\n' "$BOX";; esac
}
'''
def run(file="UsbCapture.ps1", **env):
    cfg=dict(KS="",KS_RC="0",ID=RUN,POLICY="Enforcing",DEVICE="flame",BOOT="1",SF="running",
             LISTENERS="",PROP_RC="0",HW_READY="true",KM_PRESENT="0",KM_LIST="",KM_RC="0",
             IPC="Service SurfaceFlinger: found",HOME_COMPONENT="com.example.home/.Home",
             ACT="topResumedActivity=ActivityRecord{c0 u0 com.example.home/com.example.home.Home t3}",
             WIN="mCurrentFocus=Window{aa u0 com.example.home/.Home}",BOX="")
    return subprocess.run(["sh"],input=PRE+body(file),text=True,capture_output=True,
                          env={**os.environ,**cfg,**env})
class Usb(unittest.TestCase):
    def test_keystore_is_independent(self):
        prefix = "Service android.system.keystore2.IKeystoreService/default: "
        for msg, rc, expected in (("found","0","1"), ("not found","0","0"),
                                  ("found","1","unknown"), ("found\nprivate","0","unknown")):
            x = run(KS=prefix+msg, KS_RC=rc, BOOT="0")
            self.assertIn("keystore_binder="+expected+" listeners=unknown",x.stdout)
            self.assertNotIn("private",x.stdout)

    def test_enforced_desktop(self):
        self.assertEqual(run().stdout, "V18LIVE boot=1 sf=running binder=1 home=1 focus=1 zygote=running anim=stopped qsee_node=unknown citadel_node=unknown keystore_binder=unknown listeners=unknown km40_default=unknown km41_strongbox=unknown\n")
    def test_registration_values_do_not_depend_on_desktop(self):
        for value, expected in [("true", "1"), ("false", "0"), ("1", "1"), ("0", "0"),
                                ("", "unknown"), ("TRUE", "unknown"), ("false\ntrue", "unknown")]:
            with self.subTest(value=value):
                x=run(BOOT="0",LISTENERS=value,KM_PRESENT="1",KM_LIST="FLAMEKMLIST1 1 0")
                self.assertIn("boot=0",x.stdout)
                self.assertTrue(x.stdout.endswith(f"listeners={expected} km40_default=1 km41_strongbox=0\n"))
        self.assertIn("listeners=unknown",run(LISTENERS="false",PROP_RC="1").stdout)
    def test_hidl_bit_pairs_require_valid_successful_snapshots(self):
        for km40,km41 in ((0,0),(0,1),(1,0),(1,1)):
            with self.subTest(km40=km40,km41=km41):
                self.assertIn(f"km40_default={km40} km41_strongbox={km41}",
                              run(KM_PRESENT="1",KM_LIST=f"FLAMEKMLIST1 {km40} {km41}").stdout)
        for e in (dict(KM_PRESENT="0"),dict(HW_READY="false"),dict(HW_READY=""),
                  dict(KM_RC="1"),dict(KM_RC="137"),dict(KM_LIST="FLAMEKMLIST1 0 unknown"),
                  dict(KM_LIST="FLAMEKMLIST1 1 0 /data/user/secret"),dict(KM_LIST="FLAMEKMLIST1 1 0\nprivate")):
            with self.subTest(e=e):
                x=run(**{**dict(KM_PRESENT="1",KM_LIST="FLAMEKMLIST1 1 0"),**e})
                self.assertIn("home=1 focus=1",x.stdout)
                self.assertTrue(x.stdout.endswith("km40_default=unknown km41_strongbox=unknown\n"))
                self.assertNotIn("private",x.stdout)
                self.assertNotIn("secret",x.stdout)
    def test_no_mismatch(self):
        for e in (dict(ID=OTHER),dict(ID=""),dict(POLICY="Permissive"),dict(DEVICE="coral")):
            with self.subTest(e=e):
                x=run(**e); self.assertNotEqual(x.returncode,0); self.assertEqual(x.stdout,"")
    def test_lock_or_other_window(self):
        self.assertIn("home=1 focus=0",run(WIN="mCurrentFocus=Window{a u0 StatusBar}").stdout)
    def test_process_not_binder(self):
        self.assertIn("binder=0 home=unknown focus=unknown",run(IPC="Service SurfaceFlinger: not found").stdout)
    def test_running_not_booted(self):
        self.assertIn("boot=unknown sf=running binder=1 home=unknown",run(BOOT="").stdout)
    def test_no_substring_or_static_component_match(self):
        self.assertIn("home=0",run(ACT="topResumedActivity=ActivityRecord{0 u0 com.example.home/.HomeBackup t12}").stdout)
        self.assertIn("home=unknown",run(ACT="Hist #0: ActivityRecord{0 u0 com.example.home/.Home t1}").stdout)
    def test_home_chooser_not_home(self):
        self.assertIn("home=unknown focus=unknown",run(HOME_COMPONENT="android/com.android.internal.app.ResolverActivity").stdout)
    def test_untrusted_text_not_exported(self):
        x=run(BOOT="private-path",SF="private-path",IPC="private-path"); self.assertNotIn("private",x.stdout)
    def test_retained_correlated(self):
        a="V18STATE run="+RUN+" t=18 uev=1 apex=1 sm=1 sf=1 z64=1 z32=0 sys=0 anim=1"
        b="V18EVENT run="+RUN+" t=40 kind=restart pid1=1"
        log="\n".join(["V17 stale",a.replace(RUN,OTHER),a+" /data/user/secret",b])
        x=run("LastBoot.ps1",BOX=log); self.assertEqual(set(x.stdout.strip().splitlines()),{a,b})
        self.assertFalse(run("LastBoot.ps1",BOX=a.replace(RUN,OTHER)).stdout)
    def test_cdc_boundary(self):
        c=(D/"init.c").read_text(); k=(D/"boot_watch.c").read_text()
        self.assertRegex(c,r'if\(bound\)put\("UDC","\\n"\)')
        self.assertNotIn("serialfd",k+c); self.assertNotIn("kernel_write(",k)
        self.assertNotIn("previous(serial)",c)
        for p in (D/"UsbCapture.ps1",D/"LastBoot.ps1"):
            self.assertNotRegex(p.read_text(),r"\bsetenforce\b|\badb(?:\.exe)?\s+root\b(?!\.)|\bsetprop\b")
if __name__=="__main__": unittest.main()
