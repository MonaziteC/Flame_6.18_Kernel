#!/usr/bin/env python3
"""Check *staged product output* for the proposed non-KGSL graphics profile.

This deliberately does not claim the HALs ran, ABI matched, or Android booted.
Do not pass a boot.img, a screenshot, or an empty/mock directory as release proof.
"""
import argparse
import re
import struct
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

MAPPER = "hw/mapper.minigbm.so"
EGL = ["egl/libEGL_mesa.so", "egl/libGLESv2_mesa.so"]
ALLOC = "bin/hw/android.hardware.graphics.allocator-service.minigbm"
APEX = "com.android.hardware.graphics.composer.drm_hwcomposer"
EXPECTED = {"ro.hardware.egl": "mesa", "ro.hardware.vulkan": "freedreno",
            "ro.hardware.gralloc": "minigbm", "vendor.minigbm.debug": "nocompression"}

def target_elf(path, bits):
    if not path.is_file():
        return False
    with path.open("rb") as f:
        b = f.read(64)
    # Do not mistake a 64-bit host ELF renamed as a target library for a HAL.
    return (len(b) >= 52 and b[:4] == b"\x7fELF" and b[4:6] == bytes([1 if bits == 32 else 2, 1])
            and struct.unpack_from("<H", b, 16)[0] in (2, 3)
            and struct.unpack_from("<H", b, 18)[0] == (40 if bits == 32 else 183))

def inspect(out):
    v = Path(out) / "vendor"
    errors = []
    if not v.is_dir():
        return ["missing unpacked vendor/ in PRODUCT_OUT"]
    def need(check, err):
        if not check:
            errors.append(err)
    kv = {}
    # Product policy may also put defaults in /odm; refuse conflicting duplicates.
    for rel in ("system/build.prop", "system/etc/prop.default", "system_ext/build.prop",
                "product/build.prop", "vendor/build.prop", "odm/build.prop"):
        p = Path(out) / rel
        if p.is_file():
            for line in p.read_text(errors="replace").splitlines():
                m = re.fullmatch(r"\s*([\w.]+)=(.*?)\s*", line)
                if m:
                    kv.setdefault(m[1], set()).add(m[2])
    for k,val in EXPECTED.items():
        need(kv.get(k, set()) == {val}, f"{k}: expected only {val}; got {sorted(kv.get(k, set()))}")
    need("qcom" not in kv.get("ro.hardware.hwcomposer", set()), "legacy ro.hardware.hwcomposer=qcom is active")
    need(target_elf(v / ALLOC, 64), f"missing or invalid arm64 {ALLOC}")
    # Pixel 4's 64-bit system always needs the 64-bit mapper/EGL/Vulkan stack.
    # Require the 32-bit stack only when a staged property advertises 32-bit clients.
    bitness = [("lib64",64)]
    if any(val for key,vs in kv.items() if key.endswith(".cpu.abilist32") for val in vs):
        bitness.append(("lib",32))
    for lib,bits in bitness:
        for f in (MAPPER,*EGL,"hw/vulkan.freedreno.so"):
            need(target_elf(v / lib / f,bits), f"missing or invalid target ELF {lib}/{f}")
    # APEX payload signature, VINTF inside it, and runtime activation must be
    # checked separately; this only verifies that a package (not a file name)
    # or an actual flattened service was staged.
    pkgs = [v / "apex" / (APEX + ext) for ext in (".apex",".capex")]
    def iszip(p):
        if not p.is_file():
            return False
        try:
            with zipfile.ZipFile(p) as z:
                names = set(z.namelist())
                required = ("apex_manifest.pb", "original_apex") if p.suffix == ".capex" else ("apex_manifest.pb", "apex_payload.img", "apex_pubkey")
                return all(n in names and z.getinfo(n).file_size > 0 for n in required)
        except (OSError, zipfile.BadZipFile):
            return False
    flat = v / "apex" / APEX / "bin/hw/android.hardware.composer.hwc3-service.drm"
    need(any(iszip(p) for p in pkgs) or target_elf(flat,64), "missing DRM composer vendor APEX or flattened service")
    oldsvc = re.compile(r"^\s*service\s+\S+\s+\S*(?:composer@2\.4-service(?:-sm8150)?|vendor\.qti\.hardware\.display\.allocator-service)(?:\s|$)")
    for part in ("vendor","odm"):
        root = Path(out) / part / "etc"
        for rc in sorted((root / "init").rglob("*.rc")):
            if any(oldsvc.match(line) for line in rc.read_text(errors="replace").splitlines()):
                errors.append(f"legacy graphics init service still present in {rc.relative_to(out)}")
        for xml in sorted((root / "vintf").rglob("*.xml")):
            try:
                tree = ET.parse(xml)
            except ET.ParseError:
                errors.append(f"invalid VINTF XML {xml.relative_to(out)}")
                continue
            if tree.getroot().tag != "manifest":
                continue
            for hal in tree.findall("hal"):
                if hal.get("format", "hidl") != "hidl":
                    continue
                if hal.findtext("name") in ("android.hardware.graphics.composer","android.hardware.graphics.mapper",
                                             "android.hardware.graphics.allocator","vendor.qti.hardware.display.allocator",
                                             "vendor.qti.hardware.display.mapper"):
                    errors.append(f"legacy HIDL manifest still present: {hal.findtext('name')} in {xml.relative_to(out)}")
    return errors

if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("product_out", type=Path)
    errors = inspect(p.parse_args().product_out)
    for e in errors:
        print("FAIL:", e)
    print("STAGED GRAPHICS PROFILE " + ("FAILED" if errors else "CHECKED (not runtime or desktop proof)"))
    raise SystemExit(bool(errors))
