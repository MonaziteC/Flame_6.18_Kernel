#!/usr/bin/env python3
"""Check real targeted Soong outputs; do not claim a boot, VINTF or signature verification."""
import argparse
import json
from pathlib import Path
import struct
import subprocess
import zipfile

COMPOSER = "com.android.hardware.graphics.composer"
ALLOC = "bin/hw/android.hardware.graphics.allocator-service.minigbm"
MAPPER = "hw/mapper.minigbm.so"
MESA = ("libgallium_dri.so", "egl/libEGL_mesa.so", "egl/libGLESv1_CM_mesa.so",
        "egl/libGLESv2_mesa.so", "hw/vulkan.freedreno.so")


def require(value, message):
    if not value:
        raise SystemExit(message)


def architecture(path, bits, shared=True):
    if not path.is_file():
        return False
    with path.open("rb") as source:
        elf = source.read(64)
    return (len(elf) >= 52 and elf[:4] == b"\x7fELF" and elf[5] == 1 and
            elf[4] == (2 if bits == 64 else 1) and
            struct.unpack_from("<H", elf, 16)[0] in ((3,) if shared else (2, 3)) and
            struct.unpack_from("<H", elf, 18)[0] == (183 if bits == 64 else 40))


def check_mesa_graph(path):
    commands = json.loads(path.read_text())
    files = {cmd["file"] for cmd in commands}
    for marker in ("/platform_android.c", "/u_gralloc_imapper5_api.cpp",
                   "/freedreno/drm/msm/msm_device.c", "/freedreno/a6xx/"):
        require(any(marker in f for f in files), f"{path}: missing {marker}")
    for marker in ("/u_gralloc_imapper4_api.cpp", "/freedreno/drm/kgsl/", "/android_stub/"):
        require(not any(marker in f for f in files), f"{path}: unexpected {marker}")


def find_vendor_apex(vendor):
    patterns = ("*.apex", "*.capex")
    candidates = [p for pat in patterns for p in (vendor / "apex").glob(pat)
                  if p.name.startswith(COMPOSER)]
    flat = [p for p in (vendor / "apex").glob(COMPOSER + "*")
            if p.is_dir() and not p.is_symlink()]
    require(len(candidates) + len(flat) == 1, "need exactly one staged DRM composer APEX")
    if flat:
        comp = flat[0] / "bin/hw/android.hardware.composer.hwc3-service.drm"
        require(architecture(comp, 64, shared=False), "flat composer APEX lacks the real AArch64 composer")
        return flat[0]
    apex = candidates[0]
    try:
        with zipfile.ZipFile(apex) as z:
            expected = (("apex_manifest.pb", "original_apex") if apex.suffix == ".capex"
                        else ("apex_manifest.pb", "apex_payload.img", "apex_pubkey"))
            require(all(z.getinfo(f).file_size > 0 for f in expected), "empty APEX payload metadata")
    except (zipfile.BadZipFile, KeyError) as exc:
        raise SystemExit(f"not a structured AOSP APEX: {apex.name}") from exc
    return apex


def main():
    arg = argparse.ArgumentParser(description=__doc__)
    arg.add_argument("product", type=Path)
    args = arg.parse_args()
    product = args.product.resolve(strict=True)
    vendor = product / "vendor"
    require(architecture(vendor / ALLOC, 64, shared=False), "missing AArch64 minigbm allocator service")
    mapper = vendor / "lib64" / MAPPER
    require(architecture(mapper, 64), "missing AArch64 stable-C Mapper5 component")
    symbols = subprocess.check_output(["readelf", "-W", "--dyn-syms", str(mapper)], text=True)
    for name in ("AIMapper_loadIMapper", "ANDROID_HAL_MAPPER_VERSION"):
        # Reject an undefined import or the name appearing only as a substring.
        matches = [line.split() for line in symbols.splitlines()
                   if line.split() and line.split()[-1] == name]
        require(any(len(parts) >= 8 and parts[-2] != "UND" for parts in matches),
                f"mapper.minigbm lacks defined {name}")
    apex = find_vendor_apex(vendor)

    # Inspect the actual build graph rather than accepting an unqualified
    # Mesa binary (the NDK stub/host links use many of the same ELF names).
    graphs = list(product.glob("obj*/MESON_MESA3D/build/compile_commands.json"))
    require(graphs, "missing source-built Mesa compilation database")
    for graph in graphs:
        check_mesa_graph(graph)
    for file in MESA:
        require(architecture(vendor / "lib64" / file, 64), f"missing AArch64 Mesa {file}")
    print(f"Targeted component audit passed: AArch64 allocator/Mapper5/Mesa, {apex.name}.")
    print("Still required: full staged property/VINTF/linker closure, signatures and real-device display.")


if __name__ == "__main__":
    main()
