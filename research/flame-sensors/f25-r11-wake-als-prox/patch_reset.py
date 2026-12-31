#!/usr/bin/env python3
"""Exact R10 stock-catalog derivative -> narrow ALS/proximity reset trial.

No arbitrary binary support, no changes to input, no image operations. The
replacement words are assembled from patch.S; check the original hash, BuildID
and every original instruction before writing a new local file.
"""
import argparse
import hashlib
from pathlib import Path
import struct

INPUT_SHA = "2983cdbbfb63d83feb6ae17e840c2d1a28013b614cbcccd423c172b6d1192894"
INPUT_SIZE = 656792
INPUT_ID = bytes.fromhex("ee54544316b7fd552fad5d9265e40c22")
ID_AT = 0x298
BLOCK = 0x59014
COUNT_BLOCK = 0x58fec
COUNT_OLD = (0xf0000208,0x90fffea1,0x90fffea2,0x913e4821)
COUNT_NEW = (0x52800789,0x7201039f,0x1a891349,0x17fffef8)
COUNT_ENTRIES = {0x58bd4:(0x52800789,0x14000106),0x589a8:(0x37003220,0xd503201f)}
ENTRIES = {
    0x589f4: (0x72a1dcdc, 0x14000188),
    0x58ba8: (0x089ffd1f, 0x14000125),
    0x58c1c: (0x37001fc0, 0xd503201f),
}
OLD = (
    0xd0000208,0xf9439d08,0xf9400116,0x9400ee7c,
    0xeb140008,0x54000226,0xd2d9aca9,0x9e620100,
    0xf2e839a9,0x90fffe81,0xf0fffe82,0x913fd421,
    0x913e0842,0xaa1603e0,0x9e670121,0x52801ae3,
    0x2a1503e4,0x1e611800,0x9400ec89,0x17fffef0,
)
NEW = (
    0xf9400268,0x101fa0c9,0xeb09011f,0x10204fc9,
    0xfa491104,0x1a950355,0x72a1dcdc,0x54ffce41,
    0x52b0001c,0x17fffe70,0x3940b3e9,0x350000e9,
    0x36f800dc,0x089ffd1a,0x52800dc0,0x10e4c8e1,
    0x9400f233,0xd4200000,0x089ffd1f,0x17fffed3,
)

def sha(b):return hashlib.sha256(b).hexdigest()
def sgn(n,bits):return n - (1<<bits) if n&(1<<(bits-1)) else n

def branch_target(word,pc):
    if word&0x7c000000==0x14000000:
        return pc+4*sgn(word&0x3ffffff,26)
    if word&0xff000010==0x54000000 or word&0x7e000000==0x34000000:
        return pc+4*sgn((word>>5)&0x7ffff,19)
    if word&0x7e000000==0x36000000:
        return pc+4*sgn((word>>5)&0x3fff,14)
    return None

def incoming(b,block=BLOCK,size=80):
    out=[]
    for pc in range(0x3e000,0x941b0,4):
        target=branch_target(struct.unpack_from("<I",b,pc)[0],pc)
        if target is not None and block<=target<block+size and not block<=pc<block+size:
            out.append((pc,target))
    return out

def patch(original):
    if len(original)!=INPUT_SIZE or sha(original)!=INPUT_SHA:
        raise ValueError("not exact actual R10 catalog DSO")
    if original[ID_AT:ID_AT+16]!=INPUT_ID:
        raise ValueError("Build-ID mismatch")
    if incoming(original)!=[(0x58c1c,BLOCK)]:
        raise ValueError("unexpected direct control-flow entry into stderr block")
    if tuple(struct.unpack_from("<20I",original,BLOCK))!=OLD:
        raise ValueError("original block instructions mismatch")
    if incoming(original,COUNT_BLOCK,16)!=[(0x589a8,COUNT_BLOCK)]:
        raise ValueError("unexpected direct entry into initial stderr block")
    if tuple(struct.unpack_from("<4I",original,COUNT_BLOCK))!=COUNT_OLD:
        raise ValueError("original count block instructions mismatch")
    all_entries=ENTRIES|COUNT_ENTRIES
    for pc,(old,_) in all_entries.items():
        if struct.unpack_from("<I",original,pc)[0]!=old:
            raise ValueError(f"original instruction mismatch {pc:#x}")
    dst=bytearray(original)
    struct.pack_into("<20I",dst,BLOCK,*NEW)
    struct.pack_into("<4I",dst,COUNT_BLOCK,*COUNT_NEW)
    for pc,(_,new) in all_entries.items():
        struct.pack_into("<I",dst,pc,new)
    dst[ID_AT:ID_AT+16]=hashlib.sha256(b"Flame-F25-R11-ALS-PROX-RESET-ONCE-v2\0"+bytes(dst)).digest()[:16]
    if incoming(dst)!=[(0x589f4,BLOCK),(0x58ba8,0x5903c)]:
        raise ValueError("patched branch range mismatch")
    if incoming(dst,COUNT_BLOCK,16)!=[(0x58bd4,COUNT_BLOCK)]:
        raise ValueError("patched count range mismatch")
    allowed=set(range(ID_AT,ID_AT+16))|set(range(BLOCK,BLOCK+80))|set(range(COUNT_BLOCK,COUNT_BLOCK+16))
    for pc in all_entries:allowed.update(range(pc,pc+4))
    changed={i for i,(a,b) in enumerate(zip(original,dst)) if a!=b}
    if not changed or changed-allowed:
        raise ValueError("unexpected changes outside code/BuildID")
    return bytes(dst)

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("original",type=Path)
    parser.add_argument("output",type=Path)
    parser.add_argument("--words",type=Path,help="optional objcopy .text bytes from patch.S")
    a=parser.parse_args()
    if a.words:
        expected=struct.pack("<29I",*NEW,*(v[1] for v in ENTRIES.values()),*COUNT_NEW,*(v[1] for v in COUNT_ENTRIES.values()))
        if a.words.read_bytes()!=expected:raise SystemExit("assembler words do not match")
    src=a.original.read_bytes()
    out=patch(src)
    if a.output.resolve()==a.original.resolve():raise SystemExit("must write separate path")
    with a.output.open("xb") as f:f.write(out)
    print("bytes",len(out),"changed",sum(i!=j for i,j in zip(src,out)))
    print("SHA256",sha(out),"BuildID",out[ID_AT:ID_AT+16].hex())
