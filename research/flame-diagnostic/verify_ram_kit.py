#!/usr/bin/env python3
"""Check the small deliverable contract of the Windows RAM-boot kit, not device boot."""
import argparse
import hashlib
from pathlib import Path
import re
import tempfile

IMAGES = ("1-loader.img", "2-ram.img")
NAMES = frozenset((*IMAGES, "Probe.ps1", "README.md", "SHA256SUMS"))

def require(ok, description):
    if not ok:
        raise ValueError(description)

def verify(kit, version):
    require(version.isascii() and version.isdigit(), "numeric version required")
    require(not kit.is_symlink() and kit.is_dir(), "kit must be a directory")
    entries = list(kit.iterdir())
    require({p.name for p in entries} == NAMES, "unexpected or missing kit file")
    require(all(not p.is_symlink() and p.is_file() and p.stat().st_size > 0 for p in entries),
            "symlink, empty or non-regular file")
    actual = {(hashlib.sha256((kit / n).read_bytes()).hexdigest(), n) for n in IMAGES}
    lines = (kit / "SHA256SUMS").read_text(encoding="ascii").splitlines()
    parsed = [re.fullmatch(r"([0-9a-f]{64})  ([a-z0-9.-]+)", s) for s in lines]
    require(len(parsed) == 2 and all(parsed), "malformed checksum manifest")
    require({m.groups() for m in parsed} == actual, "image digest or manifest mismatch")

    ps = (kit / "Probe.ps1").read_text(encoding="utf-8-sig")
    md = (kit / "README.md").read_text(encoding="utf-8-sig")
    # Verify the names of real inputs/outputs, not arbitrary mentions of the version.
    require(re.search(r"(?im)^\s*\$logfile\s*=\s*'boot-v"+version+r"-'", ps),
            "PowerShell output log version mismatch")
    require(re.search(r"(?im)^# Flame V"+version+r"\b", md) and
            re.findall(r"(?i)boot-v(\d+)-\*\.log", md) == [version],
            "README test or collected log version mismatch")
    require(re.search(r"(?im)^\s*if\s*\(\$msg\s+-cmatch\s+'\^FLAME"+version+r" run=", ps),
            "PowerShell frame version mismatch")

    # Regression check for the existing host entrypoint. Not a PowerShell security sandbox.
    calls = re.findall(r'(?i)\bRead-Fastboot\s+([\'"])([^\r\n\'"]+)\1', ps)
    args = [c[1] for c in calls]
    allowed = {
        "devices", "-s $id getvar product", "-s $id getvar unlocked",
        "-s $id getvar version-bootloader", "-s $id getvar current-slot",
        "-s $loader getvar version-bootloader", "-s $id boot 1-loader.img",
        "-s $loader boot 2-ram.img",
    }
    require(set(args) == allowed, "unexpected or missing fastboot call")
    require([a for a in args if " boot " in a] ==
            ["-s $id boot 1-loader.img", "-s $loader boot 2-ram.img"],
            "loader/RAM order changed")
    required = ["$devices.Count -ne 1", "getvar product", "getvar unlocked",
                "if (-not $Boot)", "getvar current-slot", "$slot -ne 'b'",
                "boot 1-loader.img", "if (-not $ready)", "boot 2-ram.img"]
    indices = [ps.find(x) for x in required]
    require(all(x >= 0 for x in indices) and indices == sorted(indices),
            "missing or misplaced device/boot gate")

def self_test(version):
    root = Path(__file__).resolve().parent
    with tempfile.TemporaryDirectory() as d:
        k = Path(d)
        for n in ("Probe.ps1", "README.md"):
            (k/n).write_bytes((root/n).read_bytes())
        for n in IMAGES:
            (k/n).write_bytes(n.encode())
        (k/"SHA256SUMS").write_text("".join(
            hashlib.sha256((k/n).read_bytes()).hexdigest()+"  "+n+"\n" for n in IMAGES))
        verify(k, version)
        def reject(change, undo):
            change()
            try:
                verify(k, version)
            except ValueError:
                pass
            else:
                raise AssertionError("negative test accepted")
            finally:
                undo()
        def amend(n, f):
            orig=(k/n).read_bytes()
            reject(lambda: (k/n).write_bytes(f(orig)), lambda: (k/n).write_bytes(orig))
        reject(lambda: (k/"usb.log").write_text("synthetic"), lambda: (k/"usb.log").unlink())
        amend(IMAGES[1], lambda b: b+b"!")
        amend("SHA256SUMS", lambda b: b+b)
        amend("Probe.ps1", lambda b: b.replace(b"boot 2-ram.img", b"flash boot 2-ram.img"))
        amend("Probe.ps1", lambda b: b.replace(b"$slot -ne 'b'", b"$slot -ne 'a'"))
        amend("README.md", lambda b: b.replace(("boot-v"+version+"-*.log").encode(), b"boot-v0-*.log"))

if __name__ == "__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--version", required=True)
    group=p.add_mutually_exclusive_group(required=True)
    group.add_argument("--kit", type=Path)
    group.add_argument("--self-test", action="store_true")
    a=p.parse_args()
    if a.self_test: self_test(a.version)
    else: verify(a.kit, a.version)
    print("RAM kit contract passed")
