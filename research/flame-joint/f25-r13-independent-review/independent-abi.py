#!/usr/bin/env python3
"""Read-only independent ABI audit of real R13 linked modules using GNU readelf."""
import argparse
import collections
import hashlib
import json
import os
from pathlib import Path
import re
import struct
import subprocess
import sys
import zipfile

RELEASE = "6.18.39-4k-g3dd93d5f1d92-dirty-f25-r13-joint"
SOURCE = "g3dd93d5f1d92-dirty"
CONFIG = "ea81082b5f68415789db98a5077fbefeb8b4f2f89310d09a2f9e8b921c02b1a4"
SYMVERS = "d3bc088495848fe2f18660693f1ed41017e96f3bb0208f5d34dc6551747d8853"
R11_RECEIPT = "Flame-R11/evidence/r11-module-abi.json"


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(4 << 20), b""):
            h.update(block)
    return h.hexdigest()


def readelf(*args):
    return subprocess.check_output(
        ["readelf", "--wide", *map(str, args)],
        encoding="latin-1",
        errors="strict",
        env=dict(os.environ, LC_ALL="C"),
    )


def parse(path):
    f = readelf("-h", path)
    require("AArch64" in f and "REL (Relocatable file)" in f, str(path))
    syms = readelf("-s", path)
    undef = {
        m[1] for m in re.finditer(
            r"^\s*\d+:\s+[0-9a-f]+\s+\d+\s+(?:\S+\s+)GLOBAL\s+\S+\s+UND\s+([^\s]+)\s*$",
            syms,
            re.M,
        )
    }
    meta = {}
    for k, v in re.findall(r"^\s*\[\s*[0-9a-f]+\]\s+(\w+)=(.*)$",
                           readelf("-p", ".modinfo", path), re.M):
        if k in ("name", "depends", "vermagic", "scmversion"):
            require(k not in meta, "ambiguous modinfo: " + k)
            meta[k] = v
    layout = readelf("-S", path)
    sections = set(re.findall(r"^\s*\[\s*\d+\]\s+(\S+)\s+\S+\s+[0-9a-f]+", layout, re.M))
    b = b"".join(
        bytes.fromhex("".join(m.groups()[1:]))
        for m in re.finditer(
            r"^\s*0x([0-9a-f]+)\s+([0-9a-f]{8}) ([0-9a-f]{8}) ([0-9a-f]{8}) ([0-9a-f]{8})\s",
            readelf("-x", "__versions", path),
            re.M,
        )
    )
    require(len(b) >= 64 and len(b) % 64 == 0 and not
            {"__version_ext_names", "__version_ext_crcs"} & sections,
            "missing/incorrect CRC section: " + str(path))
    crc = {}
    for c, s in struct.iter_unpack("<Q56s", b):
        name = s.split(b"\0", 1)[0].decode("ascii")
        require(bool(name) and name not in crc and c < 2**32,
                "ambiguous CRC record in " + str(path))
        crc[name] = c
    require(undef <= crc.keys(), "unversioned undefined symbol " + str(path))
    return meta, sections, crc, undef


def run(a):
    # The original R11 ZIP is a local input; neither it nor its contents should
    # be committed. It supplies historical module membership and ABI metadata.
    with zipfile.ZipFile(a.r11_zip) as z:
        reference = json.loads(z.read(R11_RECEIPT))
    require(reference["module_count"] == len(reference["modules"]) == 108,
            "unexpected R11 membership")
    require(reference["config_sha256"] == CONFIG and
            reference["module_symvers_sha256"] == SYMVERS, "wrong R11 ABI reference")
    dirs = {"in-tree": a.out}
    if a.kernel_only:
        require(a.early is None and a.late is None, "do not pass external trees for kernel-only mode")
    else:
        require(a.early is not None and a.late is not None, "both external build trees are required")
        dirs.update({"early": a.early, "manual-gate": a.late})
    expected = {x["module"]: x for x in reference["modules"] if x["kind"] in dirs}
    require(len(expected) == (99 if a.kernel_only else 108), "wrong module set")
    require((a.out / "include/config/kernel.release").read_text().strip() == RELEASE,
            "wrong kernel release")
    require(digest(a.out / ".config") == CONFIG and digest(a.out / "Module.symvers") == SYMVERS,
            "actual configuration or symbol export hash changed")
    exports = {}
    for d in dirs.values():
        for line in (d / "Module.symvers").read_text().splitlines():
            crc, name, provider, kind, *rest = line.split()
            value = int(crc, 16)
            item = (value, provider, kind)
            require(name not in exports or exports[name] == item, "conflicting symbol " + name)
            exports[name] = item
    observed = {}
    counts = collections.Counter()
    scm = collections.Counter()
    for k, d in dirs.items():
        for p in sorted(d.rglob("*.ko")):
            n = p.name
            require(n not in observed and n in expected and expected[n]["kind"] == k,
                    "unexpected/duplicate module " + n)
            m, s, c, u = parse(p)
            o = expected[n]
            require(m["vermagic"] == o["magic"].replace(reference["release"], RELEASE)
                    and m["vermagic"].startswith(RELEASE + " ")
                    and m["scmversion"] == SOURCE, "wrong version " + n)
            require(m["name"] == o["name"] and m["depends"] == o["depends"],
                    "changed identity/dependencies " + n)
            require((".BTF" in s) == o["BTF"] and (".BTF.base" in s) == o["BTF.base"],
                    "changed BTF layout " + n)
            with p.open("rb") as f:
                marker = b"~Module signature appended~\n"
                f.seek(-len(marker), os.SEEK_END)
                require((f.read() == marker) == o["signature_appended"],
                        "changed module signature policy " + n)
            require(all(x in exports and exports[x][0] == v for x, v in c.items()),
                    "wrong symbol CRC " + n)
            require((len(c), len(u)) == (o["crc_count"], o["strong_undefined_count"]),
                    "changed R11 import counts " + n)
            scm[m["scmversion"]] += 1
            counts[k] += len(c)
            observed[n] = {"sha256": digest(p), "crc_count": len(c),
                           "strong": len(u), "k": k}
    require(observed.keys() == expected.keys(), "missing modules")
    require(dict(counts) == ({"in-tree": 5361} if a.kernel_only else
                            {"in-tree": 5361, "early": 427, "manual-gate": 41}),
            "unexpected import totals")
    return {"release": RELEASE, "modules": len(observed), "import_counts": dict(counts),
            "count_changes_vs_R11": [], "informational_scmversion": dict(scm),
            "actual_modules": observed, "hardware_module_load_not_tested": True}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("r11_zip", type=Path)
    p.add_argument("out", type=Path, help="complete Kbuild output")
    p.add_argument("--early", type=Path, help="8 externally built early modules")
    p.add_argument("--late", type=Path, help="one externally built Venus gate")
    p.add_argument("--kernel-only", action="store_true")
    print(json.dumps(run(p.parse_args()), indent=2, sort_keys=True))
