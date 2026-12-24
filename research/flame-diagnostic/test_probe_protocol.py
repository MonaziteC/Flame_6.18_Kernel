#!/usr/bin/env python3
"""Verify the shipped Windows collector keeps complete CDC records."""
from pathlib import Path
import re
import unittest

SAMPLE = "FLAME29 run=00000000-0000-0000-0000-000000000000 t=17 uev=0 apex=0 sm=0 sf=0 z64=0 z32=0 sys=0 anim=0 ks=0 qsee=0 cit=0 wait=0 hws=0 vold=0 m0=0 m1=0 m2=0 m3=0 m4=0 m5=0 m6=0 m7=0 m8=0 m9=0 m10=0 m11=0 m12=0 m13=0 m14=0 m15=0 c0=0 n0=0 e0=0 c1=0 n1=0 e1=0 c2=0 n2=0 e2=0 c3=0 n3=0 e3=0 c4=0 n4=0 e4=0 c5=0 n5=0 e5=0 c6=0 n6=0 e6=0 c7=0 n7=0 e7=0 c8=0 n8=0 e8=0 x0=0 x1=0 x2=0 x3=0 x4=0 st0=0 sn0=0 se0=0 st1=0 sn1=0 se1=0 st2=0 sn2=0 se2=0 kd=0 kb=0 gfx_ok=0 gfx_fail=0 ge0=0 ge1=0 ge2=0 ge3=0 ge4=0 ge5=0 ge6=0 ge7=0 stage=0 pe=0 bph=0 uok=0 ufail=0 ue0=0 ue1=0 ue2=0 ue3=0 pmerr=0 opok=0 operr=0 pwr=7 fx=511 fok=0 ferr=0 fu=14 ff=0 fc=0 srcnodes=3 dstnodes=3 ssdo=4 wakeo=2 drmok=1 drmerr=0 avc=0 kmsstep=9 kmserr=0 kmsfmt=1 perm=0 auditkind=0 show=6 showerr=0 restoreerr=0 oe0=0 oe1=0 oe2=0 oe3=0 oe4=0 oe5=0 oe6=0 oe7=0 oe8=0 oe9=0 oe10=0 oe11=0 oe12=0 oe13=0 oe14=0 oe15=0 oe16=0"

class ProbeProtocolTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        script = Path(__file__).with_name("Probe.ps1").read_text(encoding="utf-8-sig")
        patterns = re.findall(r"-cmatch\s+'(\^FLAME\d+ run=[^']+)'", script)
        if len(patterns) != 1:
            raise AssertionError("expected one CDC frame matcher")
        cls.matcher = re.compile(patterns[0])
        prefix = re.match(r"\^FLAME\d+", patterns[0]).group()[1:]
        cls.frame = SAMPLE.replace("FLAME29", prefix, 1)

    def test_emitted_graphics_fields_are_accepted(self):
        self.assertIsNotNone(self.matcher.fullmatch(self.frame))

    def test_bad_frames_are_rejected(self):
        for frame in (self.frame.rsplit(" ", 1)[0],
                      re.sub(r"^FLAME\d+", "FLAME0", self.frame),
                      self.frame.replace("gfx_ok", "gfx.ok")):
            with self.subTest(frame=frame):
                self.assertIsNone(self.matcher.fullmatch(frame))

    def test_sanitized_log_lines_are_accepted_and_invalid_rejected(self):
        script = Path(__file__).with_name("Probe.ps1").read_text(encoding="utf-8-sig")
        log_patterns = re.findall(r"-cmatch\s+'(\^FL29LOG [^']+)'", script)
        self.assertEqual(len(log_patterns), 1)
        log_re = re.compile(log_patterns[0])
        self.assertIsNotNone(log_re.fullmatch("FL29LOG seq=1 [ 5.12] init: Service 'vold' exited with status 1"))
        self.assertIsNotNone(log_re.fullmatch("FL29LOG seq=42 avc: denied { read } for comm=\"vold\""))
        for bad in (
            "FL29LOG seq=1 ",
            "FL29LOG seq=x vold failed",
            "FL29LOG seq=1 bad\tcontrol",
            "FL29LOG seq=1 " + ("x" * 257),
            "FLAME0 seq=1 vold failed",
        ):
            with self.subTest(bad=bad):
                self.assertIsNone(log_re.fullmatch(bad))

if __name__ == "__main__":
    unittest.main()
