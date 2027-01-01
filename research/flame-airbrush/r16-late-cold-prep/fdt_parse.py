#!/usr/bin/env python3
"""Strict offline DT parser; no device or transport access."""
import hashlib,struct
PCIE="/soc@0/pcie@1c08000"
PHY="/soc@0/phy@1c0e000"
PM="/soc@0/spmi@c440000/pmic@4/gpio@c000"
TLMM="/soc@0/pinctrl@3100000"
PROFILE="/airbrush-profile"
BUS="/soc@0/geniqup@cc0000/i2c@c84000"
MAX_DTB=4<<20

class Stop(Exception):
    pass

def require(b,why):
    if not b:
        raise Stop(why)

def sha(b):
    return hashlib.sha256(b).hexdigest()

def u32(b):
    require(len(b)%4==0,"invalid DT cells")
    return struct.unpack(">"+str(len(b)//4)+"I",b)

def strings(b):
    require(b.endswith(b"\0"),"malformed DT string")
    try:
        return b[:-1].decode("ascii").split("\0")
    except UnicodeDecodeError:
        raise Stop("malformed DT string")

def parse_fdt(b):
    """Strict bounded parser; selection deliberately excludes /chosen and memory."""
    require(40<=len(b)<=MAX_DTB,"DTB size outside bounds")
    magic,total,os,ost,om,v,last,bt,nst,ns=struct.unpack_from(">10I",b)
    require(magic==0xd00dfeed and v>=17 and last<=17,"invalid FDT header")
    require(40<=total<=len(b) and os%4==0 and om%8==0 and
            40<=om<=total-16 and 40<=os<=total-ns and
            40<=ost<=total-nst and (os+ns<=ost or ost+nst<=os),
            "bad FDT offsets")
    i=os; end=os+ns; stack=[]; nodes={}; done=False
    while i+4<=end:
        tok=struct.unpack_from(">I",b,i)[0];i+=4
        if tok==1:
            j=b.find(b"\0",i,end)
            require(j>=0,"unterminated DT node")
            try:
                name=b[i:j].decode("ascii")
            except UnicodeDecodeError:
                raise Stop("non-ASCII node name")
            require("/" not in name and ((not nodes and not name and not stack) or
                    (bool(stack) and bool(name))),"invalid DT node")
            stack.append(name)
            path="/"+"/".join(stack[1:])
            require(path not in nodes,"duplicate DT node")
            nodes[path]={};i=(j+4)&~3
            require(len(stack)<=64,"DT depth")
        elif tok==2:
            require(bool(stack),"unbalanced DT node")
            stack.pop()
        elif tok==3:
            require(bool(stack) and i+8<=end,"bad property header")
            n,k=struct.unpack_from(">II",b,i);i+=8
            require(i+n<=end and k<nst,"bad property offsets")
            j=b.find(b"\0",ost+k,ost+nst)
            require(j>=0,"unterminated property name")
            try:
                name=b[ost+k:j].decode("ascii")
            except UnicodeDecodeError:
                raise Stop("invalid property name")
            props=nodes["/"+"/".join(stack[1:])]
            require(bool(name) and name not in props,"duplicate DT property")
            props[name]=b[i:i+n];i=(i+n+3)&~3
        elif tok==4:
            pass
        elif tok==9:
            require(not stack and "/" in nodes,"unbalanced FDT")
            done=True;break
        else:
            raise Stop("unknown DT token")
    require(done,"missing FDT end")
    return nodes

