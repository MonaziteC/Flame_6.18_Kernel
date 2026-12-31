#!/usr/bin/env python3
"""Execute actual changed A64 lanes and real original matcher/cleanup fragments
in Unicorn. External CCI/stdlib calls are modeled hooks, not device testing.
"""
import argparse
from pathlib import Path
import random
import struct
from unicorn import Uc, UC_ARCH_ARM64, UC_MODE_ARM, UC_HOOK_CODE
import unicorn.arm64_const as R
import patch_reset as p

OBJ=0x30000000
STACK=0x31000000
STOP=0x32000000
def w64(x):return struct.pack("<Q",x)
def reg(i):return getattr(R,"UC_ARM64_REG_X"+str(i))

class Machine:
    def __init__(self,b,base):
        self.base=base
        self.u=Uc(UC_ARCH_ARM64,UC_MODE_ARM)
        self.u.mem_map(base,(len(b)+4095)&~4095)
        self.u.mem_write(base,b)
        self.u.mem_map(OBJ,4096)
        self.u.mem_map(STACK,65536)
        self.u.mem_map(STOP,4096)
        self.u.reg_write(R.UC_ARM64_REG_SP,STACK+0x8000)
        self.u.hook_add(UC_HOOK_CODE,self.hook)
        self.stop=set()
        self.external={}
        self.reached=None
        self.calls=[]
    def set(self,i,v):self.u.reg_write(reg(i),v&((1<<64)-1))
    def get(self,i):return self.u.reg_read(reg(i))
    def mem(self,addr,n):return bytes(self.u.mem_read(addr,n))
    @property
    def sp(self):return self.u.reg_read(R.UC_ARM64_REG_SP)
    def hook(self,u,addr,size,user):
        va=addr-self.base
        if addr==STOP or va in self.stop:
            self.reached=va;u.emu_stop()
        elif va in self.external:
            self.calls.append((va,self.get(0),self.get(1)))
            if self.external[va] is not None:self.set(0,self.external[va])
            u.reg_write(R.UC_ARM64_REG_PC,u.reg_read(R.UC_ARM64_REG_LR))
    def run(self,va,*stop, count=2000):
        self.stop=set(stop);self.reached=None
        self.u.emu_start(self.base+va,0,count=count)
        if self.reached is None:raise AssertionError("unexpected execution/no stop")
        return self.reached

def case(b,base,vptr,target,flag,new):
    m=Machine(b,base)
    m.u.mem_write(OBJ,w64(vptr))
    m.set(19,OBJ);m.set(21,60);m.set(26,1);m.set(28,0xb280)
    m.set(0,0x12345);m.set(27,0x375)
    assert m.run(0x589f4,0x589f8)==0x589f8
    scoped=target and new
    assert m.get(0)==0x12345 and m.get(27)==0x375
    assert m.get(21)==(1 if scoped else 60)
    assert m.get(28)==(2147483648 if scoped else 250000000)
    # The real decrement after one wait/callback iteration, then original
    # block tests remaining count/mark after stock client destructor.
    m.u.mem_write(m.sp+0x2c,bytes([flag]))
    assert m.run(0x58aac,0x58ab0)==0x58ab0
    if scoped or flag:
        assert m.run(0x58b68,0x58ba4,0x589fc)==0x58ba4
    else:
        assert m.run(0x58b68,0x58ba4,0x589fc)==0x589fc
        m.set(21,0)  # model the eventual stock exhaustion, no worker changes
    for initial_reset in (0,1):
        m.u.mem_write(OBJ+0x10b,bytes([initial_reset]))
        reached=m.run(0x58ba4,0x58bac,0x95920)
        fail=scoped and not flag
        assert reached==(0x95920 if fail else 0x58bac)
        assert m.mem(OBJ+0x10b,1)==bytes([1 if fail else 0])
        if fail:
            assert m.get(0)==110
            assert m.get(1)==base+0x2296c
            assert m.u.reg_read(R.UC_ARM64_REG_LR)==base+0x59058
            assert m.mem(base+0x2296c,34).startswith(b"reset was done. do suid discovery")
        else:
            remaining=m.get(21)
            assert m.run(0x58bd4,0x58bdc)==0x58bdc
            assert m.get(21)==(1-remaining if scoped else 60-remaining)
            m.set(21,remaining)

def matcher(b,base,values,match):
    m=Machine(b,base)
    lam=OBJ+0x400;vec=OBJ+0x480;items=OBJ+0x500;flag=OBJ+0x800
    target=(0x12af73388849d9b1,0xf08748106a870ef9)
    m.u.mem_write(OBJ+0x110,w64(target[0])+w64(target[1]))
    m.u.mem_write(lam+8,w64(OBJ)+w64(flag))
    if values:m.u.mem_write(items,b"".join(w64(a)+w64(z) for a,z in values))
    m.u.mem_write(vec,w64(items)+w64(items+16*len(values))+w64(items+16*len(values)))
    m.set(0,lam);m.set(2,vec)
    m.u.reg_write(R.UC_ARM64_REG_LR,STOP)
    m.external={0x94200:0,0x94770:None,0x94790:None,0x94c90:None}
    m.run(0x5ea70)
    assert m.mem(flag,1)==bytes([int(match)])
    assert any(c[0]==0x94770 and c[1]==OBJ+0x204 for c in m.calls)
    assert any(c[0]==0x94790 and c[1]==OBJ+0x204 for c in m.calls)
    assert any(c[0]==0x94c90 for c in m.calls)==match

def cleanup(b,base):
    # Execute the existing landing/return fragments, not an emulated
    # implementation of C++ exception runtime. LSDA checked separately.
    m=Machine(b,base);m.set(0,OBJ+0x500);m.set(20,OBJ+0x1a8)
    m.external={0x94790:None}
    assert m.run(0x58900,0x94340)==0x94340
    assert m.get(0)==OBJ+0x500 and m.calls==[(0x94790,OBJ+0x1a8,0)]
    m=Machine(b,base);m.set(0,OBJ+0x500);m.set(1,1)
    m.external={0x94450:OBJ+0x500,0x94200:0,0x94580:None}
    assert m.run(0x52700,0x5254c)==0x5254c
    assert m.get(0)&0xffffffff==0xffffffff
    assert [a[0] for a in m.calls]==[0x94450,0x94200,0x94580]
    # Actual outer ASH stop and result propagation.
    m=Machine(b,base);m.set(0,0xffffffff);m.set(19,12345)
    m.external={0x95350:0}
    assert m.run(0x523cc,0x523dc)==0x523dc
    assert m.get(0)&0xffffffff==0xffffffff
    assert m.calls[0][0:2]==(0x95350,12345)
    # Stock HIDL error mapping, -1 is a genuine non-OK result.
    m=Machine(b,base);m.set(20,0xffffffff)
    assert m.run(0x5fb10,0x5fb38)==0x5fb38
    assert m.get(20)&0xffffffff==0xffffffff

def uleb(b,i):
    v=sh=0
    while True:
        q=b[i];i+=1;v|=(q&127)<<sh
        if q<128:return v,i
        sh+=7
        assert sh<64

def ranges(b,fde,fn):
    # Exact original FDE encoding zPLR: LSDA pcrel signed 8-byte.
    p=0x347f8+fde+17
    i=p+struct.unpack_from("<q",b,p)[0]
    assert b[i]==255;i+=1
    typ=b[i];i+=1
    tb=0
    if typ!=255:
        assert typ==0x9c
        off,i=uleb(b,i);tb=i+off
    assert b[i]==1;i+=1
    size,i=uleb(b,i);end=i+size;out=[]
    while i<end:
        start,i=uleb(b,i);length,i=uleb(b,i);pad,i=uleb(b,i);act,i=uleb(b,i)
        out.append((fn+start,fn+start+length,fn+pad if pad else 0,act))
    assert i==end
    return out,tb

def lsda(b):
    assert (0x58eb4,0x590ac,0,0) in ranges(b,0x6180,0x58928)[0]
    assert (0x588c8,0x588d0,0x58900,0) in ranges(b,0x6158,0x5882c)[0]
    rr,tb=ranges(b,0x5dc8,0x52430)
    assert (0x5255c,0x52618,0x52700,3) in rr and tb==0x1e95c
    assert tb-8+struct.unpack_from("<q",b,tb-8)[0]==0x9df50
    assert (0x52388,0x523cc,0x523f0,0) in ranges(b,0x5d98,0x52354)[0]

def main():
    a=argparse.ArgumentParser();a.add_argument("original",type=Path);a.add_argument("candidate",type=Path)
    args=a.parse_args();old=args.original.read_bytes();new=args.candidate.read_bytes()
    assert p.patch(old)==new
    assert p.sha(new)=="43dbed65fa9b79904b5fe45b934b836f6b765828290eaeb87faa914b810df049"
    for at in [0,1,0x589f4,0x58ba8,0x59014,0x298,655791]:
        wrong=bytearray(old);wrong[at]^=1
        try:p.patch(bytes(wrong))
        except ValueError:pass
        else:raise AssertionError("wrong input accepted")
    assert old[0x1db20:0x3d7a4]==new[0x1db20:0x3d7a4]
    lsda(old);lsda(new)
    rng=random.Random(57618)
    n=0
    for base in [0x10000000,0x20000000,0x7000000000]:
        for v in [0x98430,0x99a18,0x97868,0x98158,0x98cc8,0x992f0,0x98428,0x99a20]+[rng.randrange(0,0x100000,8) for _ in range(24)]:
            for flag in (0,1):
                for isnew,blob in ((False,old),(True,new)):
                    case(blob,base,base+v,v in (0x98430,0x99a18),flag,isnew)
                    n+=1
        for blob in (old,new):
            t=(0x12af73388849d9b1,0xf08748106a870ef9)
            matcher(blob,base,[],False)
            matcher(blob,base,[(t[0],t[1]^1)],False)
            matcher(blob,base,[(t[0]^1,t[1])],False)
            matcher(blob,base,[(1,2),t,(3,4)],True)
            cleanup(blob,base)
    print(f"PASS {n} actual decoded branch lanes, original exact SUID matcher and original lock/exception/ASH/result fragments; LSDA exact.")
    print("No physical QMI or full runtime unwind executed.")

if __name__=="__main__":main()
