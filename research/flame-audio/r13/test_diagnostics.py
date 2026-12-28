#!/usr/bin/env python3
"""Exercise exactly the shell here-strings consumed by Test-Audio.ps1.
No real /sys, ADB or phone writes. This is not a PowerShell or physical test.
"""
from pathlib import Path
import tempfile, subprocess, re, unittest, os

ps = Path(__file__).with_name("Test-Audio.ps1").read_text()
def shell_probe(name):
    return re.search(r"(?ms)^\$"+name+r" = @'\n(.*?)\n'@$", ps).group(1)
def run(name, root):
    script = shell_probe(name)
    script = script.replace("/sys/", str(root)+"/sys/")
    return subprocess.run(["/bin/sh", "-c", script], text=True,
                          capture_output=True, timeout=10)
def fields(text,key):
    return re.findall(r"(?m)^"+re.escape(key)+r"=(.*)$",text)
def q6_valid(text, root):
    # Mirror host gate. Exact expected paths are fixture-relative only.
    return (fields(text,"Q6ASM_MATCH_COUNT")==["1"] and
            len(fields(text,"Q6ASM_DEVICE"))==1 and
            fields(text,"Q6ASM_DRIVER")==[str(root/"sys/bus/platform/drivers/q6asm-dai")] and
            len(fields(text,"Q6ASM_GROUP"))==1 and
            re.fullmatch(re.escape(str(root)) + r"/sys/kernel/iommu_groups/[0-9]+",fields(text,"Q6ASM_GROUP")[0]) and
            fields(text,"Q6ASM_GROUP_TYPE") in (["DMA"],["DMA-FQ"]) and
            fields(text,"Q6ASM_GROUP_HAS_DEVICE")==["1"] and
            fields(text,"Q6ASM_GROUP_MEMBER")==fields(text,"Q6ASM_DEVICE"))
class Fixture(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(dir=Path(__file__).parent)
        self.root=Path(self.tmp.name)
        for directory in ("sys/bus/platform/devices","sys/bus/platform/drivers/q6asm-dai","sys/bus/platform/drivers/flame-core-calibration-owner","sys/bus/aprbus/devices",
                          "sys/devices","sys/kernel/iommu_groups","sys/class/remoteproc",
                          "sys/fs/pstore","sys/firmware/devicetree/base"):
            (self.root/directory).mkdir(parents=True)
    def tearDown(self):
        self.tmp.cleanup()
    def add(self,name="real-q6",compatible=b"qcom,q6asm-dais\x00",group="17",dtype="DMA",
            driver=True,member=True,group_link=True):
        dev=self.root/"sys/devices"/name
        dev.mkdir()
        of=self.root/"sys/firmware/devicetree/base"/name
        of.mkdir()
        (of/"compatible").write_bytes(compatible)
        (of/"iommus").write_bytes(bytes.fromhex("000000060000180100000000"))
        (dev/"of_node").symlink_to(of)
        (self.root/"sys/bus/platform/devices"/name).symlink_to(dev)
        if driver:
            (dev/"driver").symlink_to(self.root/"sys/bus/platform/drivers/q6asm-dai")
        g=self.root/"sys/kernel/iommu_groups"/group
        (g/"devices").mkdir(parents=True,exist_ok=True)
        if dtype:
            (g/"type").write_text(dtype+"\n")
        if member:
            (g/"devices"/name).symlink_to(dev)
        if group_link:
            (dev/"iommu_group").symlink_to(g)
        return dev
    def probe(self):
        r=run("Q6asmProbe",self.root)
        self.assertEqual(r.returncode,0,r.stderr)
        return r.stdout
    def test_absent(self):
        o=self.probe()
        self.assertEqual(fields(o,"Q6ASM_MATCH_COUNT"),["0"])
        self.assertFalse(q6_valid(o,self.root))
    def test_near_name_not_compatible(self):
        self.add(compatible=b"qcom,q6asm-dais-foo\x00")
        self.assertEqual(fields(self.probe(),"Q6ASM_MATCH_COUNT"),["0"])
    def test_actual_dma_owner(self):
        self.add(name="service-at-seven:dais")
        o=self.probe()
        self.assertTrue(q6_valid(o,self.root))
        self.assertEqual(fields(o,'Q6ASM_DT_SID_MATCH'),['1'])
        self.assertNotIn('00 00 00 06',o)
    def test_dma_fq(self):
        self.add(dtype="DMA-FQ")
        self.assertTrue(q6_valid(self.probe(),self.root))
    def test_identity_rejected(self):
        self.add(dtype="identity")
        self.assertFalse(q6_valid(self.probe(),self.root))
    def test_unknown_type(self):
        self.add(dtype=None)
        self.assertFalse(q6_valid(self.probe(),self.root))
    def test_no_group(self):
        self.add(group_link=False)
        self.assertFalse(q6_valid(self.probe(),self.root))
    def test_nonmember(self):
        self.add(member=False)
        self.assertFalse(q6_valid(self.probe(),self.root))
    def test_other_group_member(self):
        self.add()
        peer=self.root/"sys/devices/unrelated"
        peer.mkdir()
        (self.root/"sys/kernel/iommu_groups/17/devices/unrelated").symlink_to(peer)
        self.assertFalse(q6_valid(self.probe(),self.root))
    def test_unbound(self):
        self.add(driver=False)
        self.assertFalse(q6_valid(self.probe(),self.root))
    def test_two_actual_devices(self):
        self.add(name="first")
        self.add(name="second")
        o=self.probe()
        self.assertEqual(fields(o,"Q6ASM_MATCH_COUNT"),["2"])
        self.assertFalse(q6_valid(o,self.root))
    def test_rproc_actual_names_states(self):
        for i,(name,state) in enumerate([("slpi","running"),("modem","running"),("cdsp","running"),("adsp","offline")]):
            p=self.root/"sys/class/remoteproc"/f"remoteproc{i}"
            p.mkdir()
            (p/"name").write_text(name+"\n")
            (p/"state").write_text(state+"\n")
        o=run("RprocProbe",self.root)
        self.assertEqual(o.returncode,0)
        self.assertEqual(fields(o.stdout,"RPROC"),["slpi:running","modem:running","cdsp:running","adsp:offline"])
    def test_empty_pstore(self):
        o=run("PstoreProbe",self.root)
        self.assertEqual(o.returncode,0)
        self.assertEqual(fields(o.stdout,"PSTORE_KERNEL_FILE_COUNT"),["0"])
    def test_pstore_only_kernel_no_delete(self):
        base=self.root/"sys/fs/pstore"
        (base/"console-ramoops-0").write_text("boot message\n")
        (base/"dmesg-ramoops-0").write_text("context fault\n")
        (base/"pmsg-ramoops-0").write_text("PRIVATE_DO_NOT_READ\n")
        o=run("PstoreProbe",self.root)
        self.assertEqual(o.returncode,0)
        self.assertEqual(fields(o.stdout,"PSTORE_KERNEL_FILE_COUNT"),["2"])
        self.assertIn("boot message",o.stdout)
        self.assertIn("context fault",o.stdout)
        self.assertNotIn("PRIVATE_DO_NOT_READ",o.stdout)
        self.assertEqual(len(list(base.iterdir())),3)
    def test_unavailable_pstore(self):
        (self.root/"sys/fs/pstore").rmdir()
        o=run("PstoreProbe",self.root)
        self.assertNotEqual(o.returncode,0)
        self.assertIn("PSTORE_UNAVAILABLE",o.stdout)

    def add_cal(self,group="31",dtype="DMA",member=True,bound=True,
                sid="00001b21",ph="00000041",coreph="00000041",core_reg="00000003"):
        dev=self.root/"sys/devices/calibration"
        dev.mkdir()
        of=self.root/"sys/firmware/devicetree/base/audio-calibration"
        of.mkdir()
        (of/"compatible").write_bytes(b"google,flame-audio-calibration\x00")
        (of/"iommus").write_bytes(bytes.fromhex("00000006"+sid+"00000000"))
        (of/"google,apr-core").write_bytes(bytes.fromhex(ph))
        (dev/"of_node").symlink_to(of)
        (self.root/"sys/bus/platform/devices/calibration").symlink_to(dev)
        if bound: (dev/"driver").symlink_to(self.root/"sys/bus/platform/drivers/flame-core-calibration-owner")
        g=self.root/"sys/kernel/iommu_groups"/group
        (g/"devices").mkdir(parents=True)
        (g/"type").write_text(dtype+"\n")
        if member: (g/"devices/calibration").symlink_to(dev)
        (dev/"iommu_group").symlink_to(g)
        core=self.root/"sys/devices/core"
        core.mkdir()
        c=self.root/"sys/firmware/devicetree/base/core"
        c.mkdir()
        (c/"compatible").write_bytes(b"qcom,q6core\x00")
        (c/"reg").write_bytes(bytes.fromhex(core_reg))
        (c/"phandle").write_bytes(bytes.fromhex(coreph))
        (core/"of_node").symlink_to(c)
        (self.root/"sys/bus/aprbus/devices/core").symlink_to(core)
        return dev
    def cal_probe(self):
        r=run("CalProbe",self.root)
        self.assertEqual(r.returncode,0,r.stderr)
        return r.stdout
    def cal_valid(self,o):
        return (fields(o,"CAL_MATCH_COUNT")==["1"] and
                fields(o,"CAL_OF")==[str(self.root/"sys/firmware/devicetree/base/audio-calibration")] and
                fields(o,"CAL_DRIVER")==[str(self.root/"sys/bus/platform/drivers/flame-core-calibration-owner")] and
                fields(o,"CAL_GROUP_TYPE") in (["DMA"],["DMA-FQ"]) and
                fields(o,"CAL_GROUP_HAS_DEVICE")==["1"] and
                fields(o,"CAL_GROUP_MEMBER")==fields(o,"CAL_DEVICE") and
                fields(o,"CAL_DT_SID_MATCH")==["1"] and
                fields(o,"CAL_APR_CORE_COUNT")==["1"] and
                fields(o,"CAL_APR_CORE_MATCH")==["1"])
    def test_cal_absent(self):
        self.assertFalse(self.cal_valid(self.cal_probe()))
    def test_cal_exact(self):
        self.add_cal();o=self.cal_probe()
        self.assertTrue(self.cal_valid(o));self.assertNotIn("00000041",o)
    def test_cal_wrong_sid(self):
        self.add_cal(sid="00001801")
        self.assertFalse(self.cal_valid(self.cal_probe()))
    def test_cal_wrong_apr(self):
        self.add_cal(ph="00000042")
        self.assertFalse(self.cal_valid(self.cal_probe()))
    def test_cal_wrong_reg(self):
        self.add_cal(core_reg="00000007")
        self.assertFalse(self.cal_valid(self.cal_probe()))
    def test_cal_unbound(self):
        self.add_cal(bound=False)
        self.assertFalse(self.cal_valid(self.cal_probe()))
    def test_cal_nonmember(self):
        self.add_cal(member=False)
        self.assertFalse(self.cal_valid(self.cal_probe()))
    def test_cal_identity(self):
        self.add_cal(dtype="identity")
        self.assertFalse(self.cal_valid(self.cal_probe()))
    def test_cal_shared_group(self):
        self.add_cal()
        peer=self.root/"sys/devices/peer"
        peer.mkdir()
        (self.root/"sys/kernel/iommu_groups/31/devices/peer").symlink_to(peer)
        self.assertFalse(self.cal_valid(self.cal_probe()))

class PowerFixture(unittest.TestCase):
    def test_physical_supply_attributes_only(self):
        with tempfile.TemporaryDirectory(dir=Path(__file__).parent) as tmp:
            root=Path(tmp)
            supply=root/"sys/class/power_supply/battery"
            supply.mkdir(parents=True)
            for k,v in (("type","Battery"),("status","Charging"),("present","1"),("serial_number","PRIVATE")):
                (supply/k).write_text(v+"\n")
            a=run("PowerSupplyProbe",root)
            self.assertEqual(a.returncode,0)
            self.assertEqual(a.stdout.splitlines(),["POWER_SUPPLY=battery","POWER_type=Battery","POWER_status=Charging","POWER_online=unavailable","POWER_present=1"])
    def test_snapshot_contains_battery_observation(self):
        start=ps.index("function Snapshot(")
        end=ps.index("function Fields(", start)
        body=ps[start:end]
        self.assertIn("'dumpsys battery'",body)
        self.assertIn("$PowerSupplyProbe 15",body)

class StaticContract(unittest.TestCase):
    def test_one_dedicated_control_write(self):
        writes=re.findall(r"""(?m)^\s*\$reply = Phone .*?"tinymix -D \$card '([^']+)' (\d+)"\s+\d+$""",ps)
        self.assertEqual(writes,[("Flame AVCS R13 Command","1")])
        self.assertNotRegex(ps,r"""['"]Flame Media Command['"]""")
        self.assertNotRegex(ps,r"""tinymix[^\r\n]*['"]Instance ID Support['"]""")
    def test_explicit_guard_and_live_precede_write(self):
        i=ps.index("$reply = Phone")
        for token in ("if (!$LocalDmaCheck)", "Require-Q6Group $before.Group", "Require-CalGroup $before.Cal",
                      "Require-Rproc $before.Rproc", "Find-R13Card",
                      "13 0 0 0 0 0 0 0 0 0 0 0 0", "Start-Live",
                      "CreateNew,[IO.FileAccess]::Write", "final dedicated R13 pre-trigger vector"):
            self.assertLess(ps.index(token),i,token)
        self.assertIn("13 1 1 45 95 16 15 0 0 2 2 0 1",ps)
    def test_no_device_mutation_commands(self):
        for name in ("Q6asmProbe","CalProbe","RprocProbe","PowerSupplyProbe","PstoreProbe"):
            body=shell_probe(name)
            self.assertNotRegex(body,r"(?m)\b(?:rm|mv|mount|setenforce|chmod|insmod|rmmod|dd|echo\s+.*>)\b")
        self.assertNotRegex(ps,r"""['"](?:setenforce|fastboot|reboot|dmesg -c|dmesg -C|rm /sys)""")
    def test_no_remote_map_unmap_path(self):
        self.assertIn("if ($MapUnmapOnly -or $OwnerCheck) { throw",ps)
        self.assertIn("Flame AVCS R13 TX-|Flame AVCS R13 REGISTER",ps)
        self.assertNotIn("MAP_UNMAP_VECTOR_PASS",ps)
        self.assertNotIn("0x12924",ps)
        self.assertNotIn("0x12926",ps)
        self.assertIn("EXPECTED STOP step45 EOPNOTSUPP",ps)
        self.assertIn("$script:exitCode = 2",ps)
        self.assertIn("$calGrp -ceq $grp",ps)
        self.assertIn("13 1 1 45 95 16 15 0 0 2 2 0 1",ps)

if __name__=="__main__":
    unittest.main(verbosity=2)



