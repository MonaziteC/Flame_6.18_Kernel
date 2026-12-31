#!/usr/bin/env python3
"""Generate an isolated candidate from the exact authorized stock arm64 libash.

No proprietary library is included. Never modify the input or a vendor image.
Only the current-queue deadline check and unique ELF GNU Build-ID are changed.
"""
import argparse
import hashlib
import os
from pathlib import Path
import struct

STOCK_SHA256 = "0c55f97b37423d6e64b0ce1b35f08df8cd815148016d0ca63395d77b5e6225f6"
STOCK_BUILD_ID = bytes.fromhex("232a401722f4244b12dcb0b2169e16b1")
EXPECTED_SHA256 = "e734ef4b76fb78fec8bdd4d404f1068019062ec04ef25750fd530cfa3f2c6170"
EXPECTED_BUILD_ID = bytes.fromhex("ff3d33d2a84b6cee5ae4cf9ba4222d38")
PATCH_VA = 0x4cb0
NOTE_VA = 0x288
PROFILE_LOOP = 0x4c28
LOG_TAG_VA = 0x1e54
ORIGINAL = (0xeb1b001f, 0x54fffbab, 0xf9400a88, 0xb4fffb68,
            0xf9400288, 0xb0fffff3, 0x91395273)


def fail_if(test, message):
    if test:
        raise ValueError(message)


def ldr64(rt, rn, off):
    fail_if(off < 0 or off % 8 or off >= 32768, "invalid LDR offset")
    return 0xf9400000 | (off // 8 << 10) | (rn << 5) | rt


def imm19(pc, target):
    disp = target - pc
    fail_if(disp % 4 or not -(1 << 20) <= disp < 1 << 20, "branch out of range")
    return (disp // 4) & 0x7ffff


def cbz64(rt, pc, target):
    return 0xb4000000 | (imm19(pc, target) << 5) | rt


def cmp64(rn, rm):
    return 0xeb00001f | (rm << 16) | (rn << 5)


def blt(pc, target):
    return 0x5400000b | (imm19(pc, target) << 5)


def adr(rd, pc, target):
    disp = target - pc
    fail_if(not -(1 << 20) <= disp < 1 << 20, "ADR out of range")
    imm = disp & 0x1fffff
    return 0x10000000 | ((imm & 3) << 29) | ((imm >> 2) << 5) | rd


def replacement():
    # x20: locked waiter object, x0: current steady-clock nanoseconds.
    # Do not use stale x27, recorded before condition_variable wait.
    # x8: actual current begin() node (retained for unchanged logger/reason).
    return (
        ldr64(8, 20, 0x10),                # current tree size
        cbz64(8, 0x4cb4, PROFILE_LOOP),     # empty -> re-evaluate
        ldr64(8, 20, 0),                  # CURRENT earliest node
        ldr64(9, 8, 0x20),                # CURRENT earliest deadline
        cmp64(0, 9),                     # signed steady_clock::rep
        blt(0x4cc4, PROFILE_LOOP),         # current deadline still in future
        adr(19, 0x4cc8, LOG_TAG_VA),       # original log tag; one instruction
    )


def bytes_of(words):
    return struct.pack("<" + "I" * len(words), *words)


def elf_phdrs(data):
    fail_if(data[:6] != b"\x7fELF\x02\x01", "not ELF64 little endian")
    e_type, machine = struct.unpack_from("<HH", data, 16)
    fail_if((e_type, machine) != (3, 183), "not AArch64 ET_DYN")
    off = struct.unpack_from("<Q", data, 32)[0]
    entsize, count = struct.unpack_from("<HH", data, 54)
    fail_if(entsize != 56 or count != 10 or off + count * entsize > len(data),
            "unexpected program headers")
    return [struct.unpack_from("<IIQQQQQQ", data, off + i * entsize)
            for i in range(count)]


def va_to_offset(data, va, size, executable=False):
    matches = []
    for typ, flags, off, addr, _, filesz, _, _ in elf_phdrs(data):
        if typ == 1 and addr <= va and va + size <= addr + filesz:
            if executable:
                fail_if(flags != 5, "replacement window is not RX")
            else:
                fail_if(flags != 4, "expected read-only data")
            matches.append(off + va - addr)
    fail_if(len(matches) != 1 or matches[0] + size > len(data), "VA not uniquely backed")
    return matches[0]


def build_id_offset(data):
    at = va_to_offset(data, NOTE_VA, 32)
    namesz, descsz, typ = struct.unpack_from("<III", data, at)
    fail_if((namesz, descsz, typ) != (4, 16, 3) or data[at+12:at+16] != b"GNU\0",
            "unexpected GNU Build-ID note")
    return at + 16


def sha(data):
    return hashlib.sha256(data).hexdigest()


def verify_stock(data):
    fail_if(sha(data) != STOCK_SHA256, "stock SHA256 mismatch; refusing any other input")
    at = va_to_offset(data, PATCH_VA, len(ORIGINAL) * 4, executable=True)
    note = build_id_offset(data)
    fail_if(data[note:note+16] != STOCK_BUILD_ID, "stock Build-ID mismatch")
    fail_if(data[at:at+28] != bytes_of(ORIGINAL), "stock instruction mismatch")
    tag = va_to_offset(data, LOG_TAG_VA, 4)
    fail_if(data[tag:tag+4] != b"ASH\0", "unexpected unchanged log tag")
    return at, note


def candidate(data):
    at, note = verify_stock(data)
    out = bytearray(data)
    out[at:at+28] = bytes_of(replacement())
    # New deterministic unique Build-ID to distinguish future tombstones.
    # Hash entire candidate with the Build-ID descriptor zeroed, no metadata
    # or loader layout modifications. No falsely retained stock identifier.
    out[note:note+16] = bytes(16)
    new_id = hashlib.sha256(b"Flame-ASH-locked-current-deadline-v1\0" + out).digest()[:16]
    fail_if(new_id == STOCK_BUILD_ID, "unexpected Build-ID collision")
    out[note:note+16] = new_id
    out = bytes(out)
    fail_if(len(out) != len(data) or elf_phdrs(out) != elf_phdrs(data), "ELF layout changed")
    allowed = set(range(at, at+28)) | set(range(note, note+16))
    fail_if(any(a != b and i not in allowed for i, (a,b) in enumerate(zip(data,out))),
            "unexpected byte modification")
    fail_if(sha(out) != EXPECTED_SHA256 or new_id != EXPECTED_BUILD_ID,
            "candidate checksum does not match frozen output")
    return out, new_id


def main():
    p = argparse.ArgumentParser(__doc__)
    p.add_argument("stock_libash", type=Path)
    p.add_argument("new_candidate", type=Path)
    a = p.parse_args()
    fail_if(a.stock_libash.resolve() == a.new_candidate.resolve(), "input/output must differ")
    fail_if(not a.stock_libash.is_file(), "input is not a file")
    raw = a.stock_libash.read_bytes()
    out, build_id = candidate(raw)
    # O_EXCL prevents overriding an existing patch or original input.
    fd = os.open(a.new_candidate, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
    with os.fdopen(fd, "wb") as dst:
        dst.write(out)
    print("Stock SHA256:", sha(raw))
    print("Candidate SHA256:", sha(out))
    print("Candidate Build-ID:", build_id.hex())
    print("Candidate instruction words:", " ".join(f"{w:08x}" for w in replacement()))
    print("No vendor image modified; isolated candidate only.")


if __name__ == "__main__":
    main()
