#!/usr/bin/env python3
"""Independently parse actual R13 module BTF and relocate distilled external BTF to the real kernel."""
import argparse
import ctypes as c
import hashlib
import json
import os
from pathlib import Path
import re
import struct
import subprocess

VMLINUX = "cd2c3bcca96aefdf59426e646fe23439165e3e7c75775d30834c6ece2f00107b"


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(4 << 20), b""):
            h.update(block)
    return h.hexdigest()


def runner(a):
    lib = c.CDLL(a.libbpf, use_errno=True)
    vp, u32, cp = c.c_void_p, c.c_uint32, c.c_char_p

    def bind(n, r, *args):
        f = getattr(lib, n)
        f.argtypes = args
        f.restype = r
        return f

    parse = bind("btf__parse", vp, cp, vp)
    split = bind("btf__parse_split", vp, cp, vp)
    count = bind("btf__type_cnt", u32, vp)
    by_id = bind("btf__type_by_id", vp, vp, u32)
    string = bind("btf__str_by_offset", cp, vp, u32)
    size = bind("btf__resolve_size", c.c_longlong, vp, u32)
    free = bind("btf__free", None, vp)
    new = bind("btf__new", vp, vp, u32)
    relocate = bind("btf__relocate", c.c_int, vp, vp)
    get_error = bind("libbpf_get_error", c.c_long, vp)

    def valid(obj):
        return bool(obj) and get_error(obj) == 0

    def hdr(obj, i):
        p = by_id(obj, i)
        require(bool(p), "missing BTF type")
        return struct.unpack("<III", c.string_at(p, 12))

    require(digest(a.out / "vmlinux") == VMLINUX, "wrong unstripped kernel base")
    base = parse(os.fsencode(a.out / "vmlinux"), None)
    require(valid(base), "could not parse kernel base BTF")
    basecnt = count(base)
    receipt = {}
    kh = None
    roots = (a.out, a.early, a.late)
    try:
        for p in sorted(p for d in roots for p in d.rglob("*.ko")):
            require(p.name not in receipt, "duplicate module " + p.name)
            sec = subprocess.check_output(
                ["readelf", "-SW", str(p)], encoding="latin-1",
                env=dict(os.environ, LC_ALL="C"))
            m = re.search(
                r"^\s*\[\s*\d+\]\s+\.BTF\.base\s+PROGBITS\s+[0-9a-f]+\s+([0-9a-f]+)\s+([0-9a-f]+)\s+",
                sec, re.M)
            distilled = None
            if m:
                off, ln = (int(x, 16) for x in m.groups())
                with p.open("rb") as f:
                    f.seek(off)
                    blob = f.read(ln)
                require(ln > 0 and len(blob) == ln, "truncated distilled base")
                buf = c.create_string_buffer(blob)
                distilled = new(buf, ln)
                require(valid(distilled), "invalid distilled .BTF.base: " + p.name)
            root = distilled or base
            b = split(os.fsencode(p), root)
            require(valid(b), "could not parse split BTF: " + p.name)
            try:
                num = count(b) - count(root)
                require(num > 0, "no local BTF types " + p.name)
                if distilled:
                    require(relocate(b, base) == 0,
                            "external module BTF incompatible with actual linked base: " + p.name)
                require(count(b) - basecnt == num, "relocation lost or added BTF type IDs")
                for i in range(basecnt, count(b)):
                    n, info, ty = hdr(b, i)
                    require(1 <= ((info >> 24) & 31) <= 19, "invalid BTF kind")
                    if n:
                        require(string(b, n) is not None, "invalid BTF name")
                if p.name == "kheaders.ko":
                    # Valid special zero-local-strings case: anonymous const
                    # modversion_info array with five entries. No global relaxation.
                    require(not m and num == 2, "unexpected kheaders split layout")
                    i = basecnt
                    n, info, ty = hdr(b, i)
                    require((n, info, ty) == (0, 3 << 24, 0), "not an anonymous array")
                    elem, index, nelem = struct.unpack("<III", c.string_at(by_id(b, i) + 12, 12))
                    require(elem == i + 1 and 0 < index < basecnt and nelem == 5,
                            "wrong index/element/count")
                    n, info, qualified = hdr(b, elem)
                    require(n == 0 and info == 10 << 24 and 0 < qualified < basecnt,
                            "non-const or unresolved base element")
                    for ref, expected_name, expected_kind, expected_size in (
                        (index, b"int", 1, 4), (qualified, b"modversion_info", 4, 64)
                    ):
                        n2, inf2, t2 = hdr(base, ref)
                        require(hdr(b, ref) == (n2, inf2, t2) and
                                string(base, n2) == string(b, n2) == expected_name and
                                ((inf2 >> 24) & 31) == expected_kind and
                                size(base, ref) == expected_size, "invalid base BTF reference")
                    require(size(b, i) == 320 and size(b, elem) == 64,
                            "incompatible actual BTF sizes")
                    kh = {"array_type_id": i, "const_type_id": elem,
                          "index_base_type": index, "element_base_type": qualified,
                          "element_count": nelem, "array_bytes": 320}
                receipt[p.name] = {"relocated_actual_base": bool(distilled), "new_types": num}
            finally:
                free(b)
                if distilled:
                    free(distilled)
    finally:
        free(base)
    require(len(receipt) == 108 and
            sum(x["relocated_actual_base"] for x in receipt.values()) == 9 and kh is not None,
            "wrong expected 99+9 BTF set")
    return {"modules": len(receipt), "base_type_count_with_void": basecnt,
            "kheaders": kh, "split_types": receipt,
            "hardware_module_load_not_tested": True}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("out", type=Path, help="complete R13 Kbuild output")
    p.add_argument("early", type=Path, help="8 external early module build tree")
    p.add_argument("late", type=Path, help="external late gate build tree")
    p.add_argument("--libbpf", default="libbpf.so.1", help="actual libbpf 1.5.0 shared library")
    print(json.dumps(runner(p.parse_args()), indent=2, sort_keys=True))
