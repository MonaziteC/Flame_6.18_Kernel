#!/usr/bin/env python3
"""Audit the original Mesa artifacts plus their genuine standalone dependencies.

This validates static ELF link closure for private build inputs only. It does
not establish the original phone's platform libraries or linker namespace.
Never use this bundle as a phone image or installation package.
"""
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import zipfile

ORIGINAL = {
    "arm": {
        "libEGL.so": "f87f7e01961aca83ac3ca319946faa055c3660d2ddde745e1dadb9cbde823fe5",
        "libGLESv1_CM.so": "c00640141d0b2b528893b8ad46f06390cc60c2325123521e6206d0c91b628af6",
        "libGLESv2.so": "b9289796ef132152aa83b1db7789bb710ca10b1eec9d070165f6e3358a612b04",
        "libgallium_dri.so": "fcd95565c52c0eb043771ffe8bc59a920b6f0602136c8c50adf0752bf6455f15",
        "libvulkan_freedreno.so": "566aedcd1e49afe240b900a6f96db181aad45e4038b779cad714d9043d8481a2",
    },
    "arm64": {
        "libEGL.so": "e935151fd7ca61cac97131e37ea2fb3a685fd2e3227bc545ee6a583fb0d93ecf",
        "libGLESv1_CM.so": "da804bc05a0881acc2690298b2403d9d64c5b30c1458fadc539575a828a7502b",
        "libGLESv2.so": "a5949118cc74c8f3a6e0543615a18c12078faf2e9cfe2eeab0b68c1e9b5694d4",
        "libgallium_dri.so": "76ccb23e3d34fa4860f1dd9ff772999eb4a2315a0b59189539ed98487f525a86",
        "libvulkan_freedreno.so": "cf5b0a718108c35d5699c5b9001d1782449ca7982d4464838659d749a407c9ad",
    }
}
PLATFORM = {
    "libc.so", "libdl.so", "libm.so", "liblog.so", "libz.so",
    "libcutils.so", "libhardware.so", "libnativewindow.so", "libsync.so",
    "libandroid.so",
}
ADDED = {"libdrm.so", "libc++_shared.so"}

def sha(data):
    return hashlib.sha256(data).hexdigest()

def inspect(data, name, abi):
    fd = os.memfd_create("graphics-elf")
    try:
        os.write(fd, data)
        result = subprocess.check_output(
            ["readelf", "-W", "-h", "-d", "--dyn-syms", "-V", "-S",
             f"/proc/self/fd/{fd}"], pass_fds=[fd], text=True)
    finally:
        os.close(fd)
    machine = re.search(r"^\s*Machine:\s*(.+)$", result, re.M).group(1)
    expected = "AArch64" if abi == "arm64" else "ARM"
    klass = "ELF64" if abi == "arm64" else "ELF32"
    assert machine == expected, (name, machine, expected)
    assert re.search(r"^\s*Class:\s*"+klass+r"\s*$", result, re.M)
    assert re.search(r"^\s*Type:\s*DYN\b", result, re.M), name
    assert not re.search(r"\((RPATH|RUNPATH|TEXTREL)\)", result), name
    needed = re.findall(r"\(NEEDED\)\s+Shared library: \[([^]]+)\]", result)
    soname = re.findall(r"\(SONAME\)\s+Library soname: \[([^]]+)\]", result)
    assert soname == [name], (name, soname)
    # Require an actual program section, not a name-only or symbol-only input.
    textsec = re.search(r"\]\s+\.text\s+\S+\s+[0-9a-fA-F]+\s+[0-9a-fA-F]+\s+([0-9a-fA-F]+)", result)
    assert textsec and int(textsec.group(1), 16) > 0, name
    # Translate each version index into the provider and required version.
    needs = {}
    provider = None
    in_version_needs = False
    for line in result.splitlines():
        if line.startswith("Version needs section"):
            in_version_needs = True
        if not in_version_needs:
            continue
        m = re.search(r"\bFile:\s+(\S+)", line)
        if m:
            provider = m.group(1)
        m = re.search(r"\bName:\s+(\S+).*?\bVersion:\s+(\d+)", line)
        if m and provider:
            needs[int(m.group(2))] = (provider, m.group(1))
    exports = set()
    imports = []
    for line in result.splitlines():
        m = re.match(r"\s*\d+:\s+\S+\s+\d+\s+\S+\s+(\S+)\s+(\S+)\s+(\S+)\s+(\S+)(?:\s+\((\d+)\))?", line)
        if not m:
            continue
        bind, vis, ndx, raw, idx = m.groups()
        if bind not in {"GLOBAL", "WEAK", "UNIQUE"}:
            continue
        parts = raw.split("@", 1)
        symbol = parts[0]
        ver = parts[1].lstrip("@") if len(parts) == 2 else ""
        if ndx == "UND":
            if not symbol:
                continue
            required_provider = needs.get(int(idx), ("", ver))[0] if idx else ""
            imports.append((symbol, ver, required_provider, bind))
        elif vis in {"DEFAULT", "PROTECTED"}:
            exports.add((symbol, ver))
            if not ver or "@@" in raw:
                exports.add((symbol, ""))
    assert exports, name
    assert set(needed) <= PLATFORM | set(ORIGINAL[abi]) | ADDED, (name, needed)
    return {"name": name, "sha256": sha(data), "size": len(data), "needed": needed,
            "machine": machine, "soname": soname[0], "imports": imports,
            "exports": exports, "version_needs": {str(k): v for k,v in needs.items()}}

def original_input(source, abi):
    lib = "lib64" if abi == "arm64" else "lib"
    if source.is_file():
        with zipfile.ZipFile(source) as z:
            filenames = {n for n in z.namelist() if n.endswith(".so")}
            assert filenames == {f"{lib}/{n}" for n in ORIGINAL[abi]}, filenames
            result = {n: z.read(f"{lib}/{n}") for n in ORIGINAL[abi]}
    else:
        filenames = {p.name for p in (source/lib).glob("*.so")}
        assert filenames == set(ORIGINAL[abi]), filenames
        result = {n: (source/lib/n).read_bytes() for n in ORIGINAL[abi]}
    for n, data in result.items():
        assert sha(data) == ORIGINAL[abi][n], (abi, n, sha(data))
        inspect(data,n,abi)
    print(f"{abi}: verified {len(result)} original ELF files against pinned hashes", flush=True)
    return result

def local_expected(symbol, version):
    if symbol.startswith(("drm", "__drm")):
        return "libdrm.so"
    if symbol.startswith(("_mesa_", "dri")):
        return "libgallium_dri.so"
    if not version and symbol.startswith(("_Z", "__cxa_", "_Unwind_", "__gxx_personality")):
        return "libc++_shared.so"
    return ""

def library_scope(records, name):
    seen = set()
    queue = list(records[name]["needed"])
    while queue:
        dep = queue.pop()
        if dep in seen:
            continue
        seen.add(dep)
        if dep in records:
            queue += records[dep]["needed"]
    return seen

def audit(source, abi, additions):
    files = original_input(source, abi)
    for n in ADDED:
        files[n] = (additions/n).read_bytes()
    records = {n: inspect(data,n,abi) for n,data in files.items()}
    # Every known Mesa, libdrm and C++ import must resolve in an actual local
    # ELF in its dependency graph, respecting symbol versions.
    results = {}
    local_count = 0
    for n, rec in records.items():
        scope = library_scope(records, n)
        platform = scope - set(records)
        counts = {}
        missing = []
        unresolved_platform = []
        weak = []
        for symbol, version, provider, bind in rec["imports"]:
            key = (symbol, version)
            candidates = sorted(dep for dep in scope & set(records) if key in records[dep]["exports"])
            expected = provider if provider in records else (local_expected(symbol,version) if n in ORIGINAL[abi] else "")
            if expected == n:
                expected = ""
            if expected:
                if expected not in candidates:
                    if bind == "WEAK":
                        weak.append([symbol,version,expected])
                    else:
                        missing.append([symbol,version,expected])
                else:
                    counts[expected] = counts.get(expected,0)+1
                continue
            if provider in platform:
                (weak if bind == "WEAK" else unresolved_platform).append([symbol,version,provider])
                continue
            if candidates:
                chosen = candidates[0]
                counts[chosen] = counts.get(chosen,0)+1
            elif bind == "WEAK":
                weak.append([symbol,version,provider])
            elif not platform:
                missing.append([symbol,version,provider])
            else:
                unresolved_platform.append([symbol,version,provider or "platform-provider-unverified"])
        assert not missing, (abi,n,missing)
        assert platform <= PLATFORM, (abi,n,platform)
        local_count += sum(counts.values())
        results[n] = {"sha256": rec["sha256"], "size": rec["size"],
                      "machine": rec["machine"], "soname": rec["soname"],
                      "needed": rec["needed"], "version_requirements": rec["version_needs"],
                      "resolved_internal_symbols_by_provider": counts,
                      "unverified_device_platform_libraries": sorted(platform),
                      "unverified_device_platform_symbols": unresolved_platform,
                      "unresolved_weak_symbols": weak}
    assert local_count > 0
    for n in ("libEGL.so","libgallium_dri.so","libvulkan_freedreno.so"):
        assert results[n]["resolved_internal_symbols_by_provider"].get("libdrm.so",0)>0
    assert results["libgallium_dri.so"]["resolved_internal_symbols_by_provider"].get("libc++_shared.so",0)>0
    assert results["libvulkan_freedreno.so"]["resolved_internal_symbols_by_provider"].get("libc++_shared.so",0)>0
    print(f"{abi}: {len(files)} ELF files; {local_count} internal symbol bindings; original phone platform closure NOT verified", flush=True)
    return {"abi": abi, "original_elf_count": 5, "dependency_elf_count": 2,
            "verified_internal_symbol_bindings": local_count, "device_platform_abi_verified": False,
            "deployment_package": False, "files": results}

if __name__ == "__main__":
    if len(sys.argv) == 4 and sys.argv[1] == "--input-only":
        original_input(Path(sys.argv[2]), sys.argv[3])
    elif len(sys.argv) == 5:
        source, abi, additions, report = sys.argv[1:]
        result = audit(Path(source), abi, Path(additions))
        Path(report).write_text(json.dumps(result, indent=2, sort_keys=True)+"\n")
    else:
        raise SystemExit("usage: audit.py SOURCE ABI ADDED_DIR REPORT or --input-only SOURCE ABI")
