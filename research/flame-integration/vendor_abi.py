"""Read Android vendor ELF metadata only. Never load or execute target binaries."""
import argparse
import os
from pathlib import Path
import re
import subprocess
import tempfile
from xml.etree import ElementTree as ET

REV = "8f1ff4f6b80441f8b4da2b3747d262ce5d82fbf4"
BASE = f"https://raw.githubusercontent.com/its-hecker/pixelos-flame-vendor/{REV}/proprietary/vendor/"
KM = "android.hardware.keymaster@4.0-service-qti"
SB = "android.hardware.keymaster@4.1-service.citadel"
# Direct DT_NEEDED edges from the pinned vendor recipes. Do not assume the
# private graphics interfaces have running servers just because they link.
EDGES = {
    "bin/qseecomd": {"libQSEEComAPI", "libdrmfs"},
    "bin/hw/"+KM: {"libqtikeymaster4", "android.hardware.keymaster@4.0"},
    "bin/hw/"+SB: {"libnos_citadeld_proxy", "android.hardware.keymaster@4.1-impl.nos"},
    "bin/hw/citadeld": {"libnos_client_citadel", "libnos_transport"},
    "lib64/libqtikeymaster4.so": {"libkeymasterdeviceutils", "libkeymasterutils"},
    "lib64/libkeymasterdeviceutils.so": {"libQSEEComAPI", "libion"},
    "lib64/libkeymasterutils.so": {"libQSEEComAPI"},
    "lib64/libQSEEComAPI.so": {"libion"},
    "lib64/libdrmfs.so": {"libQSEEComAPI"},
    "lib64/libsecureui.so": {"libQSEEComAPI", "vendor.display.config@1.0"},
    "lib64/lib_aion_buffer.so": {"libgrallocutils", "libqdMetaData"},
    "lib64/sensors.ssc.so": {"vendor.qti.hardware.display.mapper@3.0"},
}
# The floral board declares armeabi-v7a as a secondary architecture.
EDGES.update({name.replace("lib64/", "lib/"): deps for name, deps in EDGES.items()
              if name.startswith("lib64/")})
FORBIDDEN = {"libEGL_adreno.so", "libGLESv2_adreno.so", "libGLESv1_CM_adreno.so",
             "eglSubDriverAndroid.so", "vulkan.adreno.so", "libq3dtools_adreno.so"}


def needed(path, bits=64):
    with path.open("rb") as stream:
        h = stream.read(20)
    if (len(h) != 20 or h[:6] != b"\x7fELF"+bytes([bits//32, 1]) or
            int.from_bytes(h[18:20], "little") != {64: 183, 32: 40}[bits]):
        raise ValueError(f"expected Android ARM{bits} ELF at {path}")
    output = subprocess.check_output(["readelf", "-Wd", str(path)], text=True,
                                     env=dict(os.environ, LC_ALL="C"))
    deps = set(re.findall(r"\(NEEDED\).*?\[([^\]]+)\]", output))
    if not deps or any("/" in name for name in deps):
        raise ValueError(f"unexpected dynamic table in {path}")
    if deps & FORBIDDEN:
        raise ValueError(f"{path.name} requires removed drivers {sorted(deps & FORBIDDEN)}")
    return deps


def ion_symbols(path, imports):
    output = subprocess.check_output(["readelf","--dyn-syms","-W",str(path)],
                                     text=True,env=dict(os.environ,LC_ALL="C"))
    names = set()
    for line in output.splitlines():
        fields = line.split()
        if len(fields)<8 or fields[4] not in ("GLOBAL","WEAK") or (fields[6]=="UND")!=imports:
            continue
        if fields[7].startswith("ion_"):
            names.add(fields[7].split("@")[0])
    return names


def inspect(vendor, staged, ion_root=None):
    problems = []
    for name, required in EDGES.items():
        bits = 32 if name.startswith("lib/") else 64
        deps = needed(vendor/name, bits)
        print(name, "->", *sorted(deps), flush=True)
        missing = {n+".so" for n in required} - deps
        if missing:
            problems.append(f"{name} missing expected edges {sorted(missing)}")
        if ion_root and "libion.so" in deps:
            provider=ion_root/("lib64" if bits==64 else "lib")/"libion.so"
            needed(provider,bits)
            calls=ion_symbols(vendor/name,True)
            print(name, "imports", sorted(calls), flush=True)
            absent=calls-ion_symbols(provider,False)
            if absent:
                problems.append(f"{name} unresolved ION calls {sorted(absent)}")
        if staged:
            for dep in sorted(deps):
                if dep.removesuffix(".so") in required:
                    needed(vendor/("lib64" if bits == 64 else "lib")/dep, bits)
    xml = ET.parse(vendor/"etc/vintf/manifest"/(SB+".xml"))
    if not any(h.findtext("name") == "android.hardware.keymaster" and
               "@4.1::IKeymasterDevice/strongbox" in [e.text for e in h.findall("fqname")]
               for h in xml.findall("hal")):
        problems.append("StrongBox VINTF fragment mismatch")
    for service, binary in [("keymaster-4-0", KM), ("vendor.keymaster-4-1-citadel", SB),
                            ("vendor.citadeld", "citadeld")]:
        rc = (vendor/"etc/init"/(binary+".rc")).read_text().splitlines()
        if rc.count(f"service {service} /vendor/bin/hw/{binary}") != 1:
            problems.append(f"unexpected init service {service}")
    if problems:
        raise ValueError("\n".join(problems))
    print("Selected vendor edges verified. Runtime namespaces and HAL availability untested.")


def pinned(ion_root):
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        for name in [*EDGES, "etc/vintf/manifest/"+SB+".xml",
                     *("etc/init/"+n+".rc" for n in (KM, SB, "citadeld"))]:
            path = root/name
            path.parent.mkdir(parents=True, exist_ok=True)
            subprocess.run(["curl", "-fsSL", "--retry", "3", "--max-time", "45",
                            BASE+name, "-o", str(path)], check=True)
        inspect(root, False, ion_root)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--pinned", action="store_true")
    mode.add_argument("--product-out", type=Path)
    parser.add_argument("--ion-root",type=Path)
    args = parser.parse_args()
    if args.pinned:
        pinned(args.ion_root)
    else:
        inspect(args.product_out/"vendor", True, args.product_out/"vendor")
