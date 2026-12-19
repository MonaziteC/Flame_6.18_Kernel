#!/usr/bin/env python3
"""Run exact-ACK VGEM -> simpledrm smoke test in our isolated QEMU guest."""
import argparse
import gzip
import hashlib
import json
import os
import stat
import subprocess
import time
from pathlib import Path


def write_initrd(binary, path):
    out = bytearray()
    def entry(ino, name, mode, body=b"", rmaj=0, rmin=0):
        name = name.encode() + b"\0"
        fields = [ino, mode, 0, 0, 1, 0, len(body), 0, 0, rmaj, rmin, len(name), 0]
        out.extend(b"070701" + "".join(f"{x:08x}" for x in fields).encode("ascii") + name)
        out.extend(b"\0" * (-len(out) % 4))
        out.extend(body)
        out.extend(b"\0" * (-len(out) % 4))
    entry(1,"dev",stat.S_IFDIR|0o755)
    entry(2,"dev/console",stat.S_IFCHR|0o600,rmaj=5,rmin=1)
    entry(3,"init",stat.S_IFREG|0o755,binary.read_bytes())
    entry(4,"TRAILER!!!",0)
    path.write_bytes(gzip.compress(out,compresslevel=6,mtime=0))


def ppm_rgb(path):
    with path.open("rb") as f:
        if f.readline().strip()!=b"P6":
            raise ValueError("Expected raw P6 screenshot")
        line=f.readline().strip()
        while line.startswith(b"#"):
            line=f.readline().strip()
        w,h=map(int,line.split())
        if f.readline().strip()!=b"255":
            raise ValueError("Unexpected PPM max chroma")
        data=f.read()
    if len(data)!=w*h*3:
        raise ValueError("PPM truncated")
    # Interior 5x5 grid ensures this wasn't just the console and is uniform.
    sample = set()
    for y in range(1,6):
        for x in range(1,6):
            off=((h*y//6)*w+w*x//6)*3
            sample.add(tuple(data[off:off+3]))
    if len(sample)!=1 or data != bytes(next(iter(sample))) * (w*h):
        raise ValueError("Scanout is not uniform across the entire test frame")
    return (w,h,sample)


def launch(args):
    out=args.out.resolve()
    out.mkdir(parents=True,exist_ok=False)
    initrd=out/"guest-initrd.gz"
    write_initrd(args.init.resolve(),initrd)
    log=out/"serial.log"
    command=[str(args.qemu.resolve()),"-M","pc,accel=tcg","-cpu","max","-m","512M","-smp","1",
             "-L",str(args.qemu_data.resolve()),"-bios",str(args.seabios.resolve()),
             "-nodefaults","-device",f"VGA,romfile={args.vga_rom.resolve()}",
             "-display","none","-serial",f"file:{log}","-monitor","none","-nic","none","-no-reboot",
             "-qmp","stdio","-S","-kernel",str(args.kernel.resolve()),
             "-initrd",str(initrd),"-append",f"console=ttyS0 vga={args.vga_mode} panic=2 oops=panic"]
    with (out/"qemu-stderr.log").open("wb") as err:
        p=subprocess.Popen(command,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=err)
        try:
            greeting=json.loads(p.stdout.readline())
            if "QMP" not in greeting:
                raise RuntimeError("unexpected QMP greeting")
            def call(name,arguments=None):
                p.stdin.write(json.dumps({"execute":name,"arguments":arguments or {}}).encode()+b"\n")
                p.stdin.flush()
                while True:
                    response=json.loads(p.stdout.readline())
                    if "error" in response:
                        raise RuntimeError(f"{name}: {response}")
                    if "return" in response: return response["return"]
            call("qmp_capabilities")
            call("cont")
            def wait_marker(name):
                until=time.monotonic()+60
                while time.monotonic()<until:
                    serial=log.read_text(errors="replace") if log.exists() else ""
                    if name in serial: return
                    if "KMS_BENCH_GUEST_FAIL" in serial or p.poll() is not None:
                        raise RuntimeError("guest failed: see serial.log and qemu-stderr.log")
                    time.sleep(0.02)
                raise TimeoutError(f"serial marker {name} did not arrive")
            screens=[]
            for marker,file,color in (
                ("KMS_BENCH_PENDING_ACQUIRE","pending.ppm",(224,96,48)),
                ("KMS_BENCH_PRESENT_COMPLETE","complete.ppm",(32,160,221)),
            ):
                wait_marker(marker)
                dest=out/file
                call("screendump",{"filename":str(dest)})
                w,h,sample=ppm_rgb(dest)
                expected={color}
                if sample!=expected:
                    raise RuntimeError(f"{file}: expected {expected}, got {sample}")
                screens.append(f"{file}: {w}x{h} RGB {color} SHA256 {hashlib.sha256(dest.read_bytes()).hexdigest()}")
            wait_marker("KMS_BENCH_GUEST_PASS")
            for item in screens: print(item)
            print("PASS emulator: real cross-device PRIME, compressed modifier rejected, real IN/OUT sync_file gating, two observed scanout colors")
            if p.wait(timeout=8)!=0:
                raise RuntimeError("QEMU did not exit cleanly")
        finally:
            if p.poll() is None:
                p.terminate()
                try: p.wait(timeout=4)
                except subprocess.TimeoutExpired: p.kill(); p.wait()


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("init","kernel","qemu","qemu-data","seabios","vga-rom","out"):
        p.add_argument("--"+name,type=Path,required=True)
    p.add_argument("--vga-mode",default="0x344")
    launch(p.parse_args())
