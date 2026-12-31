#!/usr/bin/env python3
"""Read-only actual ELF audit. No private binaries included in source."""
import argparse
import subprocess
from pathlib import Path
import struct
import patch_reset as p
import test_reset as t

def capture(readelf, option, path):
    r=subprocess.run([str(readelf),option,"-W",str(path)],check=True,
                     stdout=subprocess.PIPE,stderr=subprocess.PIPE)
    return r.stdout

def instruction_at_va(b,va):
    phoff=struct.unpack_from("<Q",b,32)[0]
    entsize,count=struct.unpack_from("<HH",b,54)
    for i in range(count):
        typ,flags,off,vaddr,phys,filesz,memsz,align=struct.unpack_from(
            "<IIQQQQQQ",b,phoff+i*entsize)
        if typ==1 and vaddr<=va<=vaddr+filesz-4:
            return struct.unpack_from("<I",b,off+va-vaddr)[0]
    raise AssertionError("VA outside file-backed LOAD")

def main():
    a=argparse.ArgumentParser()
    a.add_argument("original",type=Path);a.add_argument("candidate",type=Path)
    a.add_argument("--readelf",required=True,type=Path)
    a.add_argument("--libcxx",required=True,type=Path)
    args=a.parse_args();old=args.original.read_bytes();new=args.candidate.read_bytes()
    assert p.patch(old)==new
    assert p.sha(new)=="43dbed65fa9b79904b5fe45b934b836f6b765828290eaeb87faa914b810df049"
    assert new[p.ID_AT:p.ID_AT+16].hex()=="4abeb6edef1d8846c39eef02239b69fb"
    for opt in ["-h","-l","-S","-d","-s","-r","-V"]:
        assert capture(args.readelf,opt,args.original)==capture(args.readelf,opt,args.candidate),opt
    rel=capture(args.readelf,"-r",args.original).decode()
    assert "0000000000098440" in rel and "0000000000099a28" in rel
    for va in ("0000000000098440","0000000000099a28"):
        line=next(i for i in rel.splitlines() if i.startswith(va))
        assert "_ZN10ssc_sensor8activateEv" in line
    for va,name in (("000000000009b948","_ZTV13ambient_light"),
                    ("000000000009ba30","_ZTV9proximity"),
                    ("000000000009df50","_ZTISt9exception"),
                    ("000000000009c700","_ZNSt3__120__throw_system_errorEiPKc")):
        line=next(i for i in rel.splitlines() if i.startswith(va))
        assert name in line
    # Exact ctor instructions load GOT vtable, add address point and store.
    for va,words in [(0x6a9b4,(0xf944a508,0xb900a269,0x91004108,0xf9000268)),
                     (0x7d3b0,(0xf9451908,0xb900a269,0x91004108,0xf9000268))]:
        assert struct.unpack_from("<4I",old,va)==words
    # Both target vtable activation slots point to unoverridden base activate.
    t.lsda(old);t.lsda(new)
    cxx=args.libcxx.read_bytes()
    assert p.sha(cxx)=="b3f9261acf0dc87a012eb19a1d632dab5a78a0991aa3c0ff7af351b28eb38953"
    relc=capture(args.readelf,"-r",args.libcxx).decode()
    line=next(i for i in relc.splitlines() if i.startswith("0000000000119800"))
    assert "_ZTISt13runtime_error" in line
    line=next(i for i in relc.splitlines() if i.startswith("00000000001181b0"))
    assert "_ZTISt9exception" in line
    # System_error native implementation calls real ctor and __cxa_throw.
    assert instruction_at_va(cxx,0xaf01c)==0x94018d2d
    assert instruction_at_va(cxx,0xaf034)==0x94018a09
    print("PASS exact ELF headers, segments, sections, dynamic, exported/imported symbols, relocations and versions.")
    print("PASS exact ALS/prox constructors and vtable base activate, original LSDA, actual libc++ exception inheritance/throw.")
    print("No runtime C++ unwind or hardware was executed.")

if __name__=="__main__":main()
