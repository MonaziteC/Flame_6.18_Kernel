#!/usr/bin/env python3
"""Offline directory-closure check for the PixelOS 17 Flame StrongBox userspace."""
import argparse
from collections import deque
from dataclasses import dataclass
import hashlib
import os
from pathlib import Path, PurePosixPath
import re
import stat
import subprocess
import sys
import xml.etree.ElementTree as ET


ENTRIES = {
    "vendor.citadeld": ("vendor/bin/hw/citadeld", "vendor/etc/init/citadeld.rc"),
    "vendor.keymaster-4-1-citadel": (
        "vendor/bin/hw/android.hardware.keymaster@4.1-service.citadel",
        "vendor/etc/init/android.hardware.keymaster@4.1-service.citadel.rc",
    ),
}
MANIFEST = "vendor/etc/vintf/manifest/android.hardware.keymaster@4.1-service.citadel.xml"
ENTRY_LINKER = "/system/bin/linker64"
FQNAME = "@4.1::IKeymasterDevice/strongbox"
RUNTIME = ("apex/com.android.runtime/lib64", "system/apex/com.android.runtime/lib64")
SYSTEM = ("system/lib64", "system_ext/lib64", "system/system_ext/lib64")
VENDOR = ("odm/lib64", "vendor/lib64")
BIONIC = {"libc.so", "libm.so", "libdl.so", "libdl_android.so"}
SAFE_SONAME = re.compile(r"[A-Za-z0-9_@.+-]+\.so(?:\.[A-Za-z0-9_.+-]+)?")


class CheckError(Exception):
    pass


@dataclass
class Elf:
    soname: str | None
    interp: str | None
    needed: list[str]
    defined_versions: set[str]
    version_needs: dict[int, tuple[str, str, bool]]
    exports: set[tuple[str, str]]
    imports: list[tuple[str, str, int | None]]


class Product:
    def __init__(self, directory, readelf, vndk_version):
        self.root = directory.resolve(strict=True)
        if not self.root.is_dir():
            raise CheckError("product root is not a directory")
        self.readelf = readelf
        self.vndk = (f"apex/com.android.vndk.v{vndk_version}/lib64",
                     f"system/apex/com.android.vndk.v{vndk_version}/lib64") if vndk_version else ()
        self.elf_cache = {}
        self.files = {}
        for part in ("vendor", "system"):
            location, _ = self.resolve(part)
            if not stat.S_ISDIR(location.lstat().st_mode):
                raise CheckError(f"{part}: expected directory")

    def resolve(self, logical):
        # Treat absolute image symlinks as image-root relative, never as host paths.
        todo = deque(PurePosixPath(logical.lstrip("/")).parts)
        current = []
        symlinks = 0
        while todo:
            part = todo.popleft()
            if part == "..":
                if not current:
                    raise CheckError(f"{logical}: symlink escapes image root")
                current.pop()
                continue
            path = self.root.joinpath(*current, part)
            if stat.S_ISLNK(path.lstat().st_mode):
                symlinks += 1
                if symlinks > 40:
                    raise CheckError(f"{logical}: too many symlinks")
                dest = os.readlink(path)
                if dest.startswith("/"):
                    current.clear()
                todo.extendleft(reversed(PurePosixPath(dest.lstrip("/")).parts))
            else:
                current.append(part)
        return self.root.joinpath(*current), "/".join(current)

    def regular(self, logical):
        path, canonical = self.resolve(logical)
        if not stat.S_ISREG(path.lstat().st_mode):
            raise CheckError(f"{logical}: expected regular file")
        self.files[logical] = canonical
        return path, canonical

    def digest(self, logical):
        path, _ = self.regular(logical)
        with path.open("rb") as fp:
            return hashlib.file_digest(fp, "sha256").hexdigest()

    def inspect(self, logical):
        path, canonical = self.regular(logical)
        if canonical not in self.elf_cache:
            p = subprocess.run(
                [self.readelf, "-W", "-h", "-l", "-d", "-V", "--dyn-syms", "--", str(path)],
                capture_output=True, text=True, env={**os.environ, "LC_ALL": "C"}, timeout=15,
            )
            if p.returncode or p.stderr or not re.search(r"Class:\s+ELF64\b", p.stdout) or not re.search(
                r"Data:.*little endian", p.stdout
            ) or not re.search(r"Machine:\s+AArch64\s*$", p.stdout, re.M) or not re.search(
                r"Type:\s+(DYN|EXEC)\b", p.stdout
            ):
                raise CheckError(f"{logical}: not a readable AArch64 Android executable/shared object")
            self.elf_cache[canonical] = parse_elf(logical, p.stdout)
        return self.elf_cache[canonical], canonical

    def choose(self, origin, name):
        if not SAFE_SONAME.fullmatch(name):
            raise CheckError(f"{origin}: invalid dependency name {name!r}")
        if name == "ld-android.so":
            # Android's installed linker64 has ld-android.so SONAME, and is
            # kept available to namespaces without a separate library file.
            return ENTRY_LINKER.lstrip("/")
        family = origin.split("/", 1)[0]
        is_vendor = family in ("odm", "vendor")
        # Conservative, fixed directory tiers, not a simulation of ld.config.txt.
        tiers = [RUNTIME] if name in BIONIC else []
        origin_dir = str(PurePosixPath(origin).parent)
        if origin.startswith(("apex/", "system/apex/")) and origin_dir.endswith("/lib64"):
            tiers.append((origin_dir,))
        if is_vendor:
            tiers.append(VENDOR)
            if self.vndk:
                tiers.append(self.vndk)
        tiers.append(SYSTEM)
        if name not in BIONIC:
            tiers.append(RUNTIME)
        for tier in tiers:
            found = []
            for directory in tier:
                logical = f"{directory}/{name}"
                try:
                    _, canonical = self.resolve(logical)
                except FileNotFoundError:
                    continue
                found.append((logical, canonical))
            if not found:
                continue
            if len({canonical for _, canonical in found}) > 1:
                # Identical duplicate copies within a tier are harmless. Different
                # bytes require the real image linker namespace, not a guess.
                if len({self.digest(logical) for logical, _ in found}) > 1:
                    raise CheckError(f"{origin}: ambiguous provider for {name} in {', '.join(tier)}")
            return found[0][0]
        raise CheckError(f"{origin}: missing {name} in inspected library directories")


def parse_elf(logical, text):
    gets = lambda tag: re.findall(rf"\({tag}\)[^\n]*\[([^\]\n]*)\]", text)
    if gets("RPATH") or gets("RUNPATH"):
        raise CheckError(f"{logical}: explicit runpath, not covered by this directory check")
    interp = re.search(r"\[Requesting program interpreter: ([^\]]+)\]", text)
    soname = gets("SONAME")
    if len(soname) > 1:
        raise CheckError(f"{logical}: invalid multiple SONAMEs")
    data = Elf(soname[0] if soname else None, interp[1] if interp else None,
               gets("NEEDED"), set(), {}, set(), [])
    section = provider = None
    for line in text.splitlines():
        if line.startswith("Version definition section"):
            section = "defs"
        elif line.startswith("Version needs section"):
            section = "needs"
        elif line.startswith("Version symbols section"):
            section = "symbols"
        if section == "defs":
            match = re.search(r"\bIndex: \d+.*?\bName: (\S+)", line)
            if match:
                data.defined_versions.add(match[1])
        elif section == "needs":
            match = re.search(r"\bFile: (\S+)", line)
            if match:
                provider = match[1]
            match = re.search(r"\bName: (\S+)\s+Flags: (\S+)\s+Version: (\d+)", line)
            if match:
                if not provider:
                    raise CheckError(f"{logical}: missing provider for version index")
                data.version_needs[int(match[3])] = (provider, match[1], match[2].upper() == "WEAK")
        symbol = re.fullmatch(
            r"\s*\d+:\s+\S+\s+\d+\s+\S+\s+(\S+)\s+(\S+)\s+(\S+)\s+(\S+)(?:\s+\((\d+)\))?\s*", line,
        )
        if not symbol or "@" not in symbol[4]:
            continue
        bind, visibility, index, name_rev, version_index = symbol.groups()
        name, _, version = name_rev.partition("@")
        version = version.removeprefix("@")
        if index == "UND" and bind not in ("LOCAL", "WEAK"):
            data.imports.append((name, version, int(version_index) if version_index else None))
        elif index != "UND" and bind != "LOCAL" and visibility in ("DEFAULT", "PROTECTED"):
            data.exports.add((name, version))
    return data


def manifest_ok(product):
    path, _ = product.regular(MANIFEST)
    xml = ET.parse(path).getroot()
    if xml.tag != "manifest" or xml.get("type") != "device" or not any(
               h.get("format") == "hidl" and h.findtext("name") == "android.hardware.keymaster"
               and h.findtext("transport") == "hwbinder" and h.findtext("fqname") == FQNAME
               for h in xml.findall("hal")):
        raise CheckError(f"{MANIFEST}: missing exact HIDL StrongBox 4.1 instance")


def verify(product):
    failures = set()
    try:
        manifest_ok(product)
    except (CheckError, OSError, ET.ParseError) as error:
        failures.add(f"{MANIFEST}: {error}")
    pending = deque()
    for service, (binary, rc) in ENTRIES.items():
        try:
            path, _ = product.regular(rc)
            # Check exact service/path pair, without inspecting unrelated rules.
            with path.open() as config:
                if not any(line.split()[:3] == ["service", service, f"/{binary}"] for line in config):
                    raise CheckError("missing exact service executable")
        except (CheckError, OSError) as error:
            failures.add(f"{rc}: {error}")
        pending.append((binary, True))
    visited = set()
    while pending:
        logical, executable = pending.popleft()
        if logical in visited:
            continue
        visited.add(logical)
        try:
            elf, canonical = product.inspect(logical)
            if logical == ENTRY_LINKER.lstrip("/") and (elf.soname != "ld-android.so" or elf.interp):
                raise CheckError(f"{logical}: expected standalone ld-android.so linker")
            if executable and elf.interp != ENTRY_LINKER:
                raise CheckError(f"{logical}: expected {ENTRY_LINKER} interpreter")
            if elf.interp:
                if elf.interp != ENTRY_LINKER:
                    raise CheckError(f"{logical}: unexpected interpreter {elf.interp}")
                pending.append((ENTRY_LINKER.lstrip("/"), False))
        except (CheckError, OSError, subprocess.SubprocessError) as error:
            failures.add(f"{logical}: {error}")
            continue

        providers = {}
        for name in elf.needed:
            try:
                selected = product.choose(canonical, name)
                provider, _ = product.inspect(selected)
                if provider.soname != name or provider.interp:
                    raise CheckError(f"{selected}: wrong SONAME or object kind, expected {name}")
                providers[name] = provider
                pending.append((selected, False))
            except (CheckError, OSError, subprocess.SubprocessError) as error:
                failures.add(f"{logical}: {error}")
        for name, version, weak in elf.version_needs.values():
            if not weak and name in providers and version not in providers[name].defined_versions:
                failures.add(f"{logical}: {name} lacks required version {version}")
        for symbol, version, idx in elf.imports:
            requirement = elf.version_needs.get(idx)
            if not requirement or requirement[1] != version or requirement[0] not in elf.needed:
                failures.add(f"{logical}: cannot attribute {symbol}@{version} to a direct dependency")
                continue
            name, _, _ = requirement
            if name in providers and (symbol, version) not in providers[name].exports:
                failures.add(f"{logical}: {name} does not export {symbol}@{version}")
    return failures, len(visited)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("product_out", type=Path, help="one normalized vendor/system product output")
    parser.add_argument("--reference-product-out", type=Path,
                        help="independently trusted matching output, for SHA256 identity checks")
    parser.add_argument("--vndk-version", type=int,
                        help="exact configured VNDK version, if the product uses an unpacked VNDK APEX")
    parser.add_argument("--readelf", default="readelf")
    args = parser.parse_args()
    if args.vndk_version is not None and args.vndk_version <= 0:
        parser.error("--vndk-version must be positive")
    try:
        product = Product(args.product_out, args.readelf, args.vndk_version)
        errors, files = verify(product)
        if errors:
            for detail in sorted(errors):
                print(f"FAIL {detail}", file=sys.stderr)
            return 1
        if args.reference_product_out:
            ref = Product(args.reference_product_out, args.readelf, args.vndk_version)
            if ref.root == product.root:
                raise CheckError("reference must be an independent product output")
            ref_errors, _ = verify(ref)
            if ref_errors:
                for detail in sorted(ref_errors):
                    print(f"FAIL reference: {detail}", file=sys.stderr)
                return 1
            if product.files != ref.files:
                raise CheckError("candidate and trusted reference resolve different dependency paths")
            for logical, canonical in sorted(product.files.items()):
                _, other = ref.regular(logical)
                if canonical != other or product.digest(logical) != ref.digest(logical):
                    errors.add(f"{logical}: path or SHA256 differs from trusted product output")
            if errors:
                for detail in sorted(errors):
                    print(f"FAIL {detail}", file=sys.stderr)
                return 1
            print(f"PASS directory closure: {files} AArch64 ELF objects, "
                  f"{len(product.files)} paths match the trusted reference")
        else:
            print(f"PASS directory closure: {files} AArch64 ELF objects "
                  "(exact build identity not checked without a reference)")
        print("No binaries executed. Android linker namespaces, service registration and hardware are not verified.")
        return 0
    except (CheckError, OSError, subprocess.SubprocessError) as error:
        print(f"FAIL {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
