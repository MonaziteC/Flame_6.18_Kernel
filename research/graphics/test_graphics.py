import struct
import tempfile
import unittest
import zipfile
from pathlib import Path
import audit_flame_graphics as ag

class Gate(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory()
        self.addCleanup(self.t.cleanup)
        self.out = Path(self.t.name)
        self.v = self.out / "vendor"
    def write(self, path, data):
        p = self.v / path
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data.encode() if isinstance(data,str) else data)
        return p
    def elf(self,bits=64,machine=183):
        b=bytearray(64); b[:6]=b"\x7fELF"+bytes((2 if bits==64 else 1,1))
        struct.pack_into("<HH", b,16,3,machine)
        return b
    def clean(self):
        self.write("build.prop","".join(k+"="+v+"\n" for k,v in ag.EXPECTED.items()))
        for n in [ag.ALLOC] + ["lib64/"+n for n in (ag.MAPPER,*ag.EGL,"hw/vulkan.freedreno.so")]:
            self.write(n,self.elf())
        apk=self.write("apex/"+ag.APEX+".apex",b"")
        with zipfile.ZipFile(apk,"w") as z:
            for n in ["apex_manifest.pb","apex_payload.img","apex_pubkey"]:
                z.writestr(n,b"fixture-not-a-real-package")
    def test_empty(self):
        self.assertTrue(ag.inspect(self.out))
    def test_staged_not_runtime(self):
        self.clean()
        self.assertEqual(ag.inspect(self.out),[])
    def test_matching_file_name_wrong_arch(self):
        self.clean()
        self.write("lib64/egl/libEGL_mesa.so", self.elf(machine=62))
        self.assertTrue(any("libEGL" in e for e in ag.inspect(self.out)))
    def test_truncated_apex(self):
        self.clean()
        self.write("apex/"+ag.APEX+".apex",b"PK\x03\x04")
        self.assertTrue(any("APEX" in e for e in ag.inspect(self.out)))
    def test_both_graphics_stacks(self):
        self.clean()
        self.write("etc/init/composer.rc","service vendor.hwcomposer-2-4 /vendor/bin/hw/android.hardware.graphics.composer@2.4-service-sm8150\n")
        self.write("etc/vintf/manifest.xml","<manifest><hal format='hidl'><name>android.hardware.graphics.composer</name></hal></manifest>")
        self.assertEqual(len(ag.inspect(self.out)),2)
    def test_advertised_32bit(self):
        self.clean()
        with (self.v/"build.prop").open("a") as f:
            f.write("ro.vendor.product.cpu.abilist32=armeabi-v7a\n")
        self.assertTrue(any("lib/hw/mapper" in e for e in ag.inspect(self.out)))
    def test_old_egl_active(self):
        self.clean()
        self.write("build.prop","ro.hardware.egl=adreno\nro.hardware.gralloc=qcom\nro.hardware.hwcomposer=qcom\n")
        self.assertTrue(any("adreno" in e for e in ag.inspect(self.out)))
if __name__ == "__main__":
    unittest.main()
