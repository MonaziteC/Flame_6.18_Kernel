#!/usr/bin/env python3
"""Generate/compile the frozen Android 17 graphics NDK ABI, not the HAL."""

import argparse
import concurrent.futures
from pathlib import Path
import re
import subprocess

REVISION = "0162af698935100a590b7359581ac8b1b80693e5"
BINDER_REVISION = "ae266dcb706d083868578cfedce381ef44488a07"
COMMON = "android.hardware.common-V2"
GRAPHICS = "android.hardware.graphics.common-V7"
DRM = "android.hardware.drm.common-V1"
MODULES = [
    (COMMON, "common/aidl", "29", []),
    (GRAPHICS, "graphics/common/aidl", "29", [COMMON]),
    (DRM, "drm/common/aidl", "34", []),
    ("android.hardware.graphics.allocator-V2", "graphics/allocator/aidl", "29", [GRAPHICS, COMMON]),
    ("android.hardware.graphics.allocator-V3", "graphics/allocator/aidl", "29", [GRAPHICS, COMMON]),
    ("android.hardware.graphics.composer3-V5", "graphics/composer/aidl", "34", [GRAPHICS, COMMON, DRM]),
]


def run(args, cwd=None):
    return subprocess.check_output([str(x) for x in args], cwd=cwd, text=True).strip()


def invoke(args):
    subprocess.run([str(x) for x in args], check=True)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("interfaces", type=Path)
    cli.add_argument("aidl", type=Path, help="the release's host AIDL, with matching libc++ on loader path")
    cli.add_argument("hash_gen", type=Path, help="the release's system/tools/aidl/build/hash_gen.sh")
    cli.add_argument("ndk", type=Path)
    cli.add_argument("binder_ndk", type=Path, help="exact Android 17 frameworks/native/libs/binder/ndk")
    cli.add_argument("out", type=Path)
    cli.add_argument("--allocator-only", action="store_true")
    cli.add_argument("--display", action="store_true")
    a = cli.parse_args()
    a.interfaces = a.interfaces.resolve(strict=True)
    a.aidl = a.aidl.resolve(strict=True)
    a.hash_gen = a.hash_gen.resolve(strict=True)
    binder = a.binder_ndk.resolve(strict=True)
    assert run(["git", "rev-parse", "HEAD"], binder) == BINDER_REVISION
    binder_includes = [binder / d for d in ("include_cpp", "include_ndk", "include_platform")]
    for directory, header in zip(binder_includes,
                                 ("binder_interface_utils.h", "binder_parcel.h", "binder_stability.h")):
        assert (directory / "android" / header).is_file()
    assert run(["git", "rev-parse", "HEAD"], a.interfaces) == REVISION
    assert not run(["git", "status", "--porcelain"], a.interfaces)
    out = a.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    tools = a.ndk.resolve(strict=True) / "toolchains/llvm/prebuilt/linux-x86_64/bin"
    clang = tools / "aarch64-linux-android35-clang++"
    ar = tools / "llvm-ar"
    # Do not use an unstated host ABI or generate unmarked Binder stubs.
    active = set()
    total_aidl = total_cpp = 0
    for module, path, min_sdk, deps in MODULES:
        if a.display and module.endswith("allocator-V2"):
            continue
        if a.allocator_only and module not in (COMMON, GRAPHICS, "android.hardware.graphics.allocator-V3"):
            continue
        assert set(deps) <= active
        name, version = module.rsplit("-V", 1)
        api = a.interfaces / path / "aidl_api" / name / version
        expected = (api / ".hash").read_text().splitlines()[-1]
        assert re.fullmatch(r"[0-9a-f]{40}", expected)
        location = out / module
        location.mkdir(exist_ok=True)
        checked_hash = location / "checked.hash"
        checked_hash.write_text("")
        previous = str(int(version) - 1) if version != "1" else "latest-version"
        invoke(["bash", a.hash_gen, api, previous, checked_hash])
        assert checked_hash.read_text().strip() == expected, module
        src = sorted(api.rglob("*.aidl"))
        assert src, module
        total_aidl += len(src)
        dep_args = ["-p" + str(out / d / "preprocessed.aidl") for d in deps]
        invoke([a.aidl, "--preprocess", location / "preprocessed.aidl",
                "--structured", "--stability", "vintf", *dep_args, "-I" + str(api), *src])
        h = location / "include"
        c = location / "gen"
        h.mkdir(exist_ok=True)
        c.mkdir(exist_ok=True)
        common_flags = [a.aidl, "--lang=ndk", "--structured", "--stability", "vintf",
                        "--version", version, "--hash", expected,
                        "--min_sdk_version", min_sdk, *dep_args,
                        "-I" + str(api), "-h", h, "-o", c]
        # Use the release compiler's own output, including the frozen hash.
        for aidl in src:
            invoke([*common_flags, aidl])
        cpp = sorted(c.rglob("*.cpp"))
        assert len(cpp) == len(src), module
        total_cpp += len(cpp)
        objects = location / "obj"
        objects.mkdir(exist_ok=True)
        common_cc = [clang, "-std=c++20", "-O2", "-fPIC", "-DBINDER_STABILITY_SUPPORT",
                     "-I" + str(h)]
        if a.display:
            common_cc.insert(0, "ccache")
        common_cc += ["-I" + str(i) for i in binder_includes]
        common_cc += ["-I" + str(out / d / "include") for d in deps]

        def compile_one(cpp_path):
            obj = objects / cpp_path.relative_to(c).with_suffix(".o")
            obj.parent.mkdir(parents=True, exist_ok=True)
            invoke([*common_cc, "-c", cpp_path, "-o", obj])
            return obj

        with concurrent.futures.ThreadPoolExecutor(max_workers=3) as jobs:
            members = list(jobs.map(compile_one, cpp))
        archive = location / (module + "-ndk-buildcheck.a")
        # llvm-ar rcsD writes a deterministic archive. No HAL executable is linked.
        invoke([ar, "rcsD", archive, *members])
        print(f"{module}: {len(src)} AIDL, {len(members)} AArch64 objects, frozen hash {expected}", flush=True)
        active.add(module)

    print(f"{len(active)} frozen interfaces, {total_aidl} AIDL, {total_cpp} ARM64 native compilation units.")


if __name__ == "__main__":
    main()
