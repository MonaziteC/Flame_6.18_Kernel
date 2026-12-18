#!/usr/bin/env python3
"""Build inert AArch64 objects to exercise the host-only closure checker."""
from pathlib import Path
import argparse
import shutil
import subprocess
import sys
import tempfile


HERE = Path(__file__).resolve().parent
CHECK = HERE / "check-strongbox-closure.py"
HAL = "android.hardware.keymaster@4.1-service.citadel"
SERVICE = "vendor.keymaster-4-1-citadel"
MANIFEST = f"vendor/etc/vintf/manifest/{HAL}.xml"
PLATFORM = "system/lib64/libfixture_platform.so"


def fixture(clang, tmp):
    root = tmp / "product"
    n = 0

    def compile(name, source, *, library=None, version=None, export=None, search=None, depends=None):
        nonlocal n
        n += 1
        c = tmp / f"{n}.c"
        c.write_text(source)
        dest = root / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        flags = ["-fPIC", "-fuse-ld=lld", "-nostdlib", "-O2", "-Wl,--build-id=sha1"]
        if library:
            flags += ["-shared", "-Wl,-soname," + library]
        else:
            flags += ["-pie", "-Wl,-e,_start,-dynamic-linker,/system/bin/linker64"]
        if version:
            script = tmp / f"{n}.map"
            script.write_text(f"{version} {{ global: {export}; local: *; }};\n")
            flags += [f"-Wl,--version-script={script}"]
        flags += [str(c)]
        if depends:
            flags += ["-L" + str(root / search), "-l" + depends]
        subprocess.run([clang, *flags, "-o", str(dest)], check=True)
        return dest

    # Android's real loader supplies the ld-android.so SONAME; model only
    # the filename and versioned symbol contract, not loader behavior.
    compile("apex/com.android.runtime/bin/linker64", "int loader_fixture(void) { return 1; }",
            library="ld-android.so", version="FLAME_LOADER_1", export="loader_fixture")

    def platform(version="FLAME_PLATFORM_1", export="platform", value=9,
                 soname="libfixture_platform.so"):
        return compile(PLATFORM, f"extern int loader_fixture(void);\n"
                       f"int {export}(void) {{ return {value} + loader_fixture(); }}",
                       library=soname, version=version, export=export,
                       search="apex/com.android.runtime/bin", depends=":linker64")

    platform()
    compile("vendor/lib64/libfixture_vendor.so", """
extern int platform(void);
int vendor_layer(void) { return platform(); }
""", library="libfixture_vendor.so", version="FLAME_VENDOR_1", export="vendor_layer",
            search="system/lib64", depends="fixture_platform")
    for name, service in (("citadeld", "vendor.citadeld"), (HAL, SERVICE)):
        compile("vendor/bin/hw/" + name, """
extern int vendor_layer(void);
int _start(void) { return vendor_layer(); }
""", search="vendor/lib64", depends="fixture_vendor")
        rc = root / ("vendor/etc/init/" + name + ".rc")
        rc.parent.mkdir(parents=True, exist_ok=True)
        rc.write_text(f"service {service} /vendor/bin/hw/{name}\n    class early_hal\n")
    # An image-root absolute symlink through the flattened runtime APEX.
    linker_path = root / "system/bin/linker64"
    linker_path.parent.mkdir(parents=True, exist_ok=True)
    linker_path.symlink_to("/apex/com.android.runtime/bin/linker64")
    m = root / MANIFEST
    m.parent.mkdir(parents=True, exist_ok=True)
    m.write_text("""<manifest version="1.0" type="device">
  <hal format="hidl"><name>android.hardware.keymaster</name><transport>hwbinder</transport>
  <fqname>@4.1::IKeymasterDevice/strongbox</fqname></hal>
</manifest>
""")
    return root, platform


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--clang", required=True, help="AArch64 Android Clang driver, e.g. aarch64-linux-android35-clang")
    args = p.parse_args()
    with tempfile.TemporaryDirectory(prefix="flame-strongbox-") as directory:
        d = Path(directory)
        root, platform = fixture(args.clang, d)
        ref = d / "known-good"
        shutil.copytree(root, ref, symlinks=True)
        original = (root / PLATFORM).read_bytes()

        def check(expect, *options, snippet):
            result = subprocess.run([sys.executable, str(CHECK), str(root), *options],
                                    capture_output=True, text=True)
            message = result.stdout + result.stderr
            assert result.returncode == expect and snippet in message, message
            print(f"PASS case: {snippet}")

        check(0, snippet="exact build identity not checked")
        check(0, "--reference-product-out", str(ref), snippet="match the trusted reference")
        (root / PLATFORM).unlink()
        check(1, snippet="missing libfixture_platform.so")
        platform(version="FLAME_PLATFORM_2")
        check(1, snippet="lacks required version FLAME_PLATFORM_1")
        platform(export="wrong_api")
        check(1, snippet="does not export platform@FLAME_PLATFORM_1")
        platform(soname="libwrong.so")
        check(1, snippet="wrong SONAME or object kind")
        platform(value=99)
        check(0, snippet="exact build identity not checked")
        check(1, "--reference-product-out", str(ref), snippet="SHA256 differs from trusted product output")
        (root / PLATFORM).write_bytes(original)
        shadow = root / "vendor/lib64/libfixture_platform.so"
        shutil.copy2(root / PLATFORM, shadow)
        check(1, "--reference-product-out", str(ref), snippet="resolve different dependency paths")
        shadow.unlink()
        vndk = root / "apex/com.android.vndk.v33/lib64/libfixture_platform.so"
        vndk.parent.mkdir(parents=True)
        (root / PLATFORM).rename(vndk)
        check(1, snippet="missing libfixture_platform.so")
        check(1, "--vndk-version", "34", snippet="missing libfixture_platform.so")
        check(0, "--vndk-version", "33", snippet="exact build identity not checked")
        vndk.rename(root / PLATFORM)
        (root / MANIFEST).write_text("<manifest/>")
        check(1, snippet="missing exact HIDL StrongBox 4.1 instance")
        (root / MANIFEST).write_bytes((ref / MANIFEST).read_bytes())
        entry = root / ("vendor/bin/hw/" + HAL)
        entry.unlink()
        check(1, snippet=HAL)
        shutil.copy2(ref / entry.relative_to(root), entry)
        linker = root / "system/bin/linker64"
        linker.unlink()
        linker.symlink_to("../../../host-file")
        check(1, snippet="symlink escapes image root")
        linker.unlink()
        linker.symlink_to("/apex/com.android.runtime/bin/linker64")
        check(1, "--reference-product-out", str(root), snippet="reference must be an independent product output")


if __name__ == "__main__":
    main()
