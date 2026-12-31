#!/usr/bin/env python3
"""Offline instruction-level verification of the exact-stock-derived patch.

Requires Unicorn 2.1.x. The actual AArch64 watchdog decision and original
post-decision path run with modeled queue memory under the held mutex.
Logging/SSR/clear/sleep/abort calls are intercepted; no hardware is touched.
"""
import argparse
from pathlib import Path
import random
import struct

from unicorn import Uc, UC_ARCH_ARM64, UC_MODE_ARM, UC_HOOK_CODE
from unicorn.arm64_const import (UC_ARM64_REG_X0, UC_ARM64_REG_X1, UC_ARM64_REG_X2,
                                 UC_ARM64_REG_X3, UC_ARM64_REG_X20, UC_ARM64_REG_X27,
                                 UC_ARM64_REG_X29, UC_ARM64_REG_LR, UC_ARM64_REG_SP,
                                 UC_ARM64_REG_PC)
import patch_watchdog as patch

BASE = 0x10000000
WAITER = 0x20000000
ENTRY = WAITER + 0x200
NAME = WAITER + 0x600
STACK = 0x30000000
START = BASE + patch.PATCH_VA
LOOP = BASE + patch.PROFILE_LOOP
LOG = BASE + 0x5f80
SSR = BASE + 0x6090
CLEAR = BASE + 0x4d94
SLEEP = BASE + 0x63a0
ABORT = BASE + 0x63b0


def u64(v):
    return struct.pack("<Q", v & ((1 << 64) - 1))


def u32(v):
    return struct.pack("<I", v)


class Machine:
    def __init__(self, data):
        self.mu = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
        self.mu.mem_map(BASE, (len(data) + 4095) & ~4095)
        self.mu.mem_write(BASE, data)
        self.mu.mem_map(WAITER, 4096)
        self.mu.mem_map(STACK, 4096)
        self.mu.hook_add(UC_HOOK_CODE, self.hook)

    def r(self, reg):
        return self.mu.reg_read(reg)

    def cstr(self, addr):
        raw = bytearray()
        for i in range(160):
            val = self.mu.mem_read(addr + i, 1)[0]
            if not val:
                return bytes(raw)
            raw.append(val)
        raise AssertionError("unterminated emulated string")

    def ret(self):
        self.mu.reg_write(UC_ARM64_REG_PC, self.r(UC_ARM64_REG_LR))

    def hook(self, uc, address, size, user):
        if address == LOOP:
            self.events.append(("loop",))
            uc.emu_stop()
        elif address == LOG:
            assert self.r(UC_ARM64_REG_X0) == 6
            tag = self.cstr(self.r(UC_ARM64_REG_X1))
            assert tag == b"ASH"
            msg = self.cstr(self.r(UC_ARM64_REG_X2))
            if not self.events:
                assert msg == b"Watchdog timed out during %s; forcing SLPI SSR"
                name = self.cstr(self.r(UC_ARM64_REG_X3))
                self.events.append(("timeout", name))
            else:
                assert msg == b"5 seconds until crash..."
                self.events.append(("pre-abort",))
            self.ret()
        elif address == SSR:
            self.events.append(("ssr", self.r(UC_ARM64_REG_X0) & 0xffffffff))
            self.ret()
        elif address == CLEAR:
            assert self.r(UC_ARM64_REG_X0) == WAITER
            self.events.append(("clear",))
            self.ret()
        elif address == SLEEP:
            assert struct.unpack("<q", uc.mem_read(self.r(UC_ARM64_REG_X0), 8))[0] == 5
            self.events.append(("sleep", 5))
            self.ret()
        elif address == ABORT:
            self.events.append(("abort",))
            uc.emu_stop()

    def run(self, now, old_deadline, timers):
        self.events = []
        self.mu.mem_write(WAITER, bytes(4096))
        if timers:
            # The actual tree lock guarantees a sorted begin() node at this
            # point. Model interleaving by changing the queue from what was
            # seen earlier (old_deadline=x27) to its actual current minimum.
            deadline, name, reason = min(timers)
            self.mu.mem_write(WAITER, u64(ENTRY))
            self.mu.mem_write(ENTRY + 0x20, u64(deadline))
            self.mu.mem_write(ENTRY + 0x30, u64(NAME))
            self.mu.mem_write(ENTRY + 0x38, u32(reason))
            self.mu.mem_write(NAME, name + b"\0")
        else:
            # Empty-tree guard must run before following a potentially stale
            # begin pointer. In this negative fixture it is unmapped.
            self.mu.mem_write(WAITER, u64(0xdead0000))
        self.mu.mem_write(WAITER + 0x10, u64(len(timers)))
        self.mu.reg_write(UC_ARM64_REG_X0, now & ((1 << 64)-1))
        self.mu.reg_write(UC_ARM64_REG_X20, WAITER)
        self.mu.reg_write(UC_ARM64_REG_X27, old_deadline & ((1 << 64)-1))
        self.mu.reg_write(UC_ARM64_REG_SP, STACK + 0x800)
        self.mu.reg_write(UC_ARM64_REG_X29, STACK + 0x850)
        self.mu.emu_start(START, BASE + 0x4d20, count=60)
        assert self.events and self.events[-1] in [("abort",), ("loop",)], self.events
        return self.events[:]


def oracle(now, timers):
    if not timers:
        return [("loop",)]
    deadline, name, reason = min(timers)
    if deadline > now:
        return [("loop",)]
    return [("timeout",name), ("ssr",reason), ("clear",), ("pre-abort",), ("sleep",5),("abort",)]


def main():
    p = argparse.ArgumentParser(__doc__)
    p.add_argument("stock_libash", type=Path)
    p.add_argument("candidate", type=Path)
    a = p.parse_args()
    original = a.stock_libash.read_bytes()
    actual = a.candidate.read_bytes()
    expected, new_id = patch.candidate(original)
    assert expected == actual
    assert patch.candidate(original) == (expected,new_id)
    assert patch.sha(original) == patch.STOCK_SHA256
    at,note = patch.verify_stock(original)
    changed = [i for i,(x,y) in enumerate(zip(original,actual)) if x!=y]
    allowed = set(range(at,at+28)) | set(range(note,note+16))
    assert len(original)==len(actual) and set(changed) <= allowed
    assert actual[note:note+16]==new_id and new_id!=patch.STOCK_BUILD_ID
    assert actual[0x4ccc:0x4d20] == original[0x4ccc:0x4d20]
    for offset in [0,at,at+27,note,0x4d1c,len(original)-1]:
        bad=bytearray(original);bad[offset]^=1
        try:
            patch.candidate(bytes(bad))
            raise AssertionError("accepted changed stock input")
        except ValueError:
            pass
    try:
        patch.candidate(actual)
        raise AssertionError("accepted already patched input")
    except ValueError:
        pass
    stock=Machine(original);fixed=Machine(actual)
    a0=(100,b"activate",230)
    b0=(200,b"batch",274)
    c0=(90,b"flush",334)
    # Old A guard stopped while waiter reacquires mutex; B has 100ns left.
    assert stock.run(100,100,[b0])[-1]==("abort",)
    assert fixed.run(100,100,[b0])==[("loop",)]
    # Real deadline: original exact tag/operation/reason/SSR/5s/abort survives.
    assert stock.run(100,100,[a0,b0])==fixed.run(100,100,[a0,b0])==oracle(100,[a0,b0])
    assert fixed.run(100,100,[])==[("loop",)]
    assert stock.run(100,100,[])==[("loop",)]
    # A new earlier deadline may already be expired even if prior one wasn't.
    assert stock.run(100,200,[c0,b0])==[("loop",)]
    assert fixed.run(100,200,[c0,b0])==oracle(100,[c0,b0])
    explicit=9
    genuine=0
    false_stock=0
    rng=random.Random(0xF25A5)
    for _ in range(12000):
        now=rng.randrange(0,10**12)
        old=now+rng.randrange(-10000,10001)
        timers=[(now+rng.randrange(-10000,10001),f"op{i}".encode(),i+300)
                for i in range(rng.randrange(5))]
        expect=oracle(now,timers)
        changed_path=fixed.run(now,old,timers)
        assert changed_path==expect,(now,old,timers,changed_path,expect)
        orig=stock.run(now,old,timers)
        if expect[-1]==("abort",):
            genuine+=1
            if orig[-1]==("abort",):
                assert orig==expect  # same actual earliest operation/reason
        elif orig[-1]==("abort",):
            false_stock+=1
    assert false_stock>0 and genuine>0
    print(f"PASS {explicit} focused checks + 12000 randomized exact AArch64 queue decisions")
    print(f"Genuine expired decisions={genuine}; simulated false stock SSR+abort={false_stock}; fixed false triggers=0")
    print("Original actual timeout log, reason, SSR call, clear, 5-second sleep, abort retained for real expirations.")
    print("Patch bytes and deterministic Build-ID only changed; altered/wrong/already-patched stock rejected.")
    print("This is modeled queue/CPU execution, not evidence of the specific R9 runtime timeout cause.")


if __name__ == "__main__":
    main()
