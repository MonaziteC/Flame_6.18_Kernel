#!/usr/bin/env python3
"""Post-desktop Airbrush status and offline built-kernel identity verification. No physical actions."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys

ROOT=Path(__file__).resolve().parent
DRIVER="/sys/bus/pci/drivers/flame_abc"
PCI="/sys/bus/pci/devices/0001:01:00.0"
PCIE="/soc@0/pcie@1c08000"
PHY="/soc@0/phy@1c0e000"
PM="/soc@0/spmi@c440000/pmic@4/gpio@c000"
TLMM="/soc@0/pinctrl@3100000"
CAMERA="/soc@0/geniqup@ac0000/i2c@a84000/pmic@60"
PROFILE="/airbrush-profile"
BUS="/soc@0/geniqup@cc0000/i2c@c84000"
SMMU="/soc@0/iommu@15000000"
UUID=re.compile(r"^[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}$")
DIGEST=re.compile(r"^[0-9a-f]{64}$")
SERIAL=re.compile(r"^[A-Za-z0-9_.:-]+$")
RELEASE=re.compile(r"^[A-Za-z0-9._+-]{1,128}$")
RESULT=re.compile(r"^(?:unverified -[1-9][0-9]{0,3}|observed 0x[0-9a-f]{2})$")
MAX_DTB=4<<20

# Existing GENI adapter only. No probing I2C, driver binding or module load.
GENI_QUERY=('for p in /sys/bus/i2c/devices/i2c-*; do '
            '[ -d "$p" ] || continue; '
            'n=$(readlink -f "$p/of_node") || continue; '
            '[ "$n" = /sys/firmware/devicetree/base'+BUS+' ] || continue; '
            'd=$(readlink -f "$p/device/driver"); '
            'if [ "${d##*/}" != geni_i2c ]; then echo wrong-driver; '
            'elif [ -e "/sys/bus/i2c/devices/${p##*i2c-}-0066" ]; then echo address-owned; '
            'else echo ready; fi; done')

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

def dt_gate(blob):
    t=parse_fdt(blob)
    observed={}
    def prop(n,k):
        require(n in t and k in t[n],"missing DT %s/%s"%(n,k))
        p=t[n][k]
        observed[n+"/"+k]=p.hex()
        return p
    def optional(n,k):
        if n in t and k in t[n]:
            return prop(n,k)
        observed[n+"/"+k]=None
        return None
    def eq(n,k,b):
        require(prop(n,k)==b,"unexpected DT %s/%s"%(n,k))
    def cells(n,k,*expected):
        require(u32(prop(n,k))==expected,"incorrect DT cells %s/%s"%(n,k))
    def handle(n):
        x=u32(prop(n,"phandle"))
        require(len(x)==1 and x[0]!=0,"bad DT phandle")
        return x[0]
    require("google,floral-sm8150" in strings(prop("/","compatible")),
            "not Floral DT")
    require("qcom,pcie-sm8150" in strings(prop(PCIE,"compatible")),
            "not expected PCIe host")
    require(strings(prop(PM,"compatible"))==["qcom,pm8150l-gpio","qcom,spmi-gpio"],
            "wrong PMIC GPIO")
    for n in (PCIE,PHY,PROFILE):
        eq(n,"status",b"disabled\0")
    eq(BUS,"status",b"okay\0")
    eq(PCIE,"google,abc-manual-id",b"")
    eq(PCIE,"google,flame-abc-single-bar",b"")
    eq(PROFILE,"compatible",b"google,flame-abc-b0-normal\0")
    cells(PCIE,"linux,pci-domain",1)
    s=handle(SMMU);p=handle(PM);l=handle(TLMM)
    cells(PCIE,"iommu-map",0,s,0x1e00,1,0x100,s,0x1e7e,1)
    mask=optional(PCIE,"iommu-map-mask")
    require(mask is None or u32(mask) in ((0xffff,),(0xffffffff,)),"aliased requester IDs")
    cells(PCIE,"perst-gpios",p,2,1)
    cells(PCIE,"ab-ready-gpios",p,10,0)
    cells(PCIE,"ab-pmic-ready-gpios",p,11,0)
    cells(PCIE,"ab-fw-patch-gpios",p,1,0)
    cells(PCIE,"ab-pon-gpios",l,29,0)
    cells(CAMERA,"enable-gpios",l,102,0)
    cells(PCIE,"google,abc-profile",handle(PROFILE))
    cells(PROFILE,"i2c-bus",handle(BUS))
    require(optional(PROFILE,"google,expected-pmic-id") is None and
            optional(PCIE,"enable-gpio") is None,
            "unexpected expected PMIC or enable pin")
    # Pin all safety-relevant properties in the exact selected nodes, including
    # pinctrl phandles and their electrical-state definitions. Deliberately do
    # not hash /chosen, memory or unrelated bootloader data.
    for n in (PCIE,PHY,PROFILE,BUS,CAMERA):
        observed[n+"/*"]={k:v.hex() for k,v in sorted(t[n].items())}
    pin_ids=set()
    for n in (PCIE,PHY,PROFILE,BUS,CAMERA):
        for k,value in t[n].items():
            if re.fullmatch(r"pinctrl-[0-9]+",k):
                pin_ids.update(u32(value))
    unique={}
    for n,p in t.items():
        if "phandle" in p:
            ids=u32(p["phandle"])
            require(len(ids)==1,"bad phandle")
            if ids[0] in pin_ids:
                require(ids[0] not in unique,"duplicate pinctrl")
                unique[ids[0]]=n
    require(pin_ids==set(unique),"unresolved pinctrl definition")
    for n in unique.values():
        for path,values in t.items():
            if path==n or path.startswith(n+"/"):
                observed[path+"/*"]={k:v.hex() for k,v in sorted(values.items())}
    # Pin the entire board to catch any other node newly claiming a shared
    # GPIO, pinctrl or controller. U-Boot is allowed to change only /chosen
    # and top-level memory nodes; all other changes force review, not a
    # permissive retry. No property bytes are emitted to the host report.
    def runtime_mutable(path):
        return path=="/chosen" or path.startswith("/chosen/") or bool(
            re.fullmatch(r"/memory(?:@[^/]+)?(?:/.*)?",path))
    observed["__board__"]={n:{k:v.hex() for k,v in sorted(props.items())}
        for n,props in sorted(t.items()) if not runtime_mutable(n)}
    return sha(json.dumps(observed,sort_keys=True,separators=(",",":")).encode())

def valid_notes(b):
    require(12<=len(b)<=65536,"kernel note size outside bounds")
    i=0; ids=[]
    while i+12<=len(b):
        nn,nd,k=struct.unpack_from("<III",b,i);i+=12
        name_end=i+nn;desc=(name_end+3)&~3;desc_end=desc+nd
        require(desc_end<=len(b),"bad kernel notes")
        if k==3 and b[i:name_end]==b"GNU\0":
            require(8<=nd<=64,"invalid build id")
            ids.append(b[desc:desc_end])
        i=(desc_end+3)&~3
    require((i==len(b) or not any(b[i:])) and len(ids)==1 and any(ids[0]),"expected one GNU build ID")
    return sha(b)

def vmlinux_notes(path,image,release):
    # Final unstripped ARM64 ELF plus the actual Kbuild Image, raw or gzip.
    # CONFIG_RELOCATABLE yields ET_DYN. Ordinary shared objects do not have
    # the ARM64 kernel image/header, kernel anchors, and matching boot bytes.
    with Path(path).open("rb") as f:
        f.seek(0,2); size=f.tell()
        def read(off,n,cap=128<<20):
            require(0<=off<=size and 0<=n<=min(size-off,cap),"invalid ELF segment")
            f.seek(off)
            b=f.read(n);require(len(b)==n,"short ELF read");return b
        h=read(0,64)
        require(h[:6]==b"\x7fELF\x02\x01","not LE ELF64")
        ty,mach,ver=struct.unpack_from("<HHI",h,16)
        require(ty in (2,3) and mach==183 and ver==1,"not final AArch64 vmlinux")
        entry,phoff,shoff=struct.unpack_from("<QQQ",h,24)
        phent,phnum,shent,shnum,shnames=struct.unpack_from("<HHHHH",h,54)
        require(phent==56 and 1<=phnum<=256,"missing kernel load segments")
        ph=list(struct.iter_unpack("<IIQQQQQQ",read(phoff,phent*phnum)))
        loads=[p for p in ph if p[0]==1 and p[5]<=p[6] and p[2]+p[5]<=size]
        require(bool(loads),"no kernel load segment")
        require(shent==64 and 1<shnum<4096 and shnames<shnum,"ELF section table unavailable")
        sect=list(struct.iter_unpack("<IIQQQQIIQQ",read(shoff,shent*shnum)))
        def section(i,cap=128<<20):
            x=sect[i];return read(x[4],x[5],cap)
        strings=section(shnames,1<<20)
        def name(table,i):
            require(i<len(table),"invalid ELF string offset")
            j=table.find(b"\0",i)
            require(j>=0,"unterminated ELF symbol")
            return table[i:j]
        names=[name(strings,x[0]) for x in sect]
        for k in (b".head.text",b".notes",b".symtab"):
            require(names.count(k)==1,"unstripped kernel image section missing: "+k.decode())
        ni=names.index(b".notes");si=names.index(b".symtab");hi=names.index(b".head.text")
        note=sect[ni];sym=sect[si];head=sect[hi]
        require(note[2]&2 and head[2]&6==6 and head[5]>=64 and
                sym[9]==24 and sym[5]%24==0 and sym[6]<shnum,
                "ELF kernel sections malformed")
        st=section(sym[6])
        funcs={b"ab_register",b"identify_store",b"pmic_result_show",b"ab_endpoint_probe",b"start_kernel"}
        anchors={b"_text",b"_stext",b"_etext",b"_end",b"__start_notes",b"__stop_notes"}
        want=funcs|anchors|{b"linux_banner"}
        found={}
        for key,info,other,ndx,val,n in struct.iter_unpack("<IBBHQQ",section(si)):
            a=name(st,key)
            if a not in want: continue
            require(a not in found and ndx!=0 and val,"ambiguous kernel symbol "+a.decode())
            found[a]=(info,ndx,val,n)
        require(set(found)==want,"missing final kernel or built-in Airbrush symbol")
        val=lambda k:found[k][2]
        base=val(b"_text");end=val(b"_end")
        require(entry==base==head[3] and base<val(b"_stext")<val(b"_etext")<end and
                end-base<=512<<20,"not linked kernel text range")
        require(val(b"__start_notes")==note[3] and val(b"__stop_notes")==note[3]+note[5],
                "kernel notes do not match sysfs range")
        def mapped(addr,n,executable=False):
            require(any(p[3]<=addr and addr-p[3]<=p[5] and n<=p[5]-(addr-p[3]) and
                        (not executable or p[1]&1) for p in loads),"symbol not mapped in load segment")
        snapshots=[]
        def keep(addr,b,executable=False):
            require(base<=addr and len(b)<=end-addr,"image offset outside kernel")
            mapped(addr,len(b),executable)
            snapshots.append((addr-base,b))
        # Exact AArch64 Image boot header and exact kernel release from banner.
        header=read(head[4],64)
        require(header[56:60]==b"ARM\x64","ARM64 Linux Image magic missing")
        keep(base,header,True)
        b=section(ni,65536);valid_notes(b);keep(note[3],b)
        for k in funcs|{b"linux_banner"}:
            info,ndx,addr,n=found[k]
            code=k in funcs
            require(0<ndx<shnum and info&15==(2 if code else 1) and
                    val(k)>0 and 0<n<=1<<20,"invalid kernel symbol "+k.decode())
            sc=sect[ndx];delta=addr-sc[3]
            require(sc[2]&2 and (not code or sc[2]&4) and 0<=delta<=sc[5] and n<=sc[5]-delta,
                    "kernel symbol outside section")
            payload=read(sc[4]+delta,n,1<<20)
            if not code:
                require(payload.startswith(("Linux version "+release+" ").encode()) and
                        payload.endswith(b"\0"),"kernel banner release mismatch")
            keep(addr,payload,code)
    # Check against actual Kbuild Image bytes, not a detached .notes file.
    # Streaming bounded access works for Image.gz; hashes of the complete
    # binary remain required in the package's release manifest.
    import gzip
    try:
        with Path(image).open("rb") as raw:
            gz=raw.read(2)==b"\x1f\x8b";raw.seek(0)
            stream=gzip.GzipFile(fileobj=raw) if gz else raw
            with stream:
                for off,payload in sorted(snapshots):
                    stream.seek(off)
                    require(stream.read(len(payload))==payload,
                            "boot Image differs from final ELF at offset 0x%x"%off)
    except (OSError,EOFError):
        raise Stop("cannot read matching Kbuild Image")
    return b

def locate_adb():
    for p in (ROOT/"adb.exe", ROOT.parent/"adb.exe", ROOT/"adb", ROOT.parent/"adb"):
        if p.is_file():
            return str(p)
    x=shutil.which("adb")
    if x: return x
    raise Stop("adb not found; place this kit beside platform-tools")

class Adb:
    def __init__(self,path,serial):
        self.path=path;self.serial=serial
    def run(self,*args,timeout=15):
        try:
            p=subprocess.run([self.path,*args],stdout=subprocess.PIPE,stderr=subprocess.PIPE,
                             timeout=timeout,check=False)
        except (OSError,subprocess.TimeoutExpired):
            raise Stop("ADB unavailable or timed out")
        require(p.returncode==0 and not p.stderr,"ADB command failed (exit %d)"%p.returncode)
        return p.stdout
    def devices(self):
        try:
            lines=self.run("devices").decode("ascii").splitlines()
        except UnicodeDecodeError:
            raise Stop("bad ADB device list")
        require(lines and lines[0].strip()=="List of devices attached","unexpected device list")
        rows=[x.split() for x in lines[1:] if x.strip()]
        require(len(rows)==1 and len(rows[0])==2 and rows[0][1]=="device" and
                SERIAL.fullmatch(rows[0][0]),"connect exactly one authorized device")
        if self.serial:
            require(self.serial==rows[0][0],"ADB serial mismatch")
        else: self.serial=rows[0][0]
    def query(self,cmd):
        b=self.run("-s",self.serial,"shell",cmd)
        try:
            return b.decode("ascii").strip()
        except UnicodeDecodeError:
            raise Stop("unexpected query response")
    def raw(self,cmd):
        return self.run("-s",self.serial,"exec-out",cmd)
    def epoch(self):
        # Parse single response, include server start-time in addition to boot ID
        # and PID, and an explicit check of framework boot completion.
        v=self.query("set -e; getprop sys.boot_completed; cat /proc/sys/kernel/random/boot_id; "
                     "p=$(pidof system_server); echo \"$p\"; cat /proc/$p/stat").splitlines()
        require(len(v)==4 and v[0]=="1" and UUID.fullmatch(v[1]) and
                re.fullmatch(r"[1-9][0-9]*",v[2]),"Android desktop epoch not established")
        m=re.fullmatch(r"([1-9][0-9]*) \(system_server\) (.*)",v[3])
        require(m and m[1]==v[2],"system_server changed")
        fields=m[2].split() # field 3 state; field 22 starttime at index 19
        require(len(fields)>=20 and fields[0] in ("R","S","D","I") and
                fields[19].isdigit() and int(fields[19])>0,"invalid process epoch")
        return v[1]+"/"+v[2]+"/"+fields[19]
    def inventory(self):
        self.devices()
        require(self.query("getprop ro.product.device")=="flame","not Pixel 4 flame")
        first=self.epoch()
        release=self.query("uname -r")
        require(RELEASE.fullmatch(release),"unrecognized kernel release")
        enforce=self.query("getenforce")
        available=self.query("if [ -e "+DRIVER+"/identify ] && [ -r "+DRIVER+"/pmic_result ]; then echo present; else echo absent; fi")
        require(available in ("present","absent"),"invalid interface status")
        cached=self.query("cat "+DRIVER+"/pmic_result") if available=="present" else "unavailable"
        require(cached=="unavailable" or RESULT.fullmatch(cached),"unexpected PMIC status")
        endpoint=self.query("if [ -e "+PCI+" ]; then echo present; else echo absent; fi")
        require(endpoint in ("present","absent"),"invalid endpoint status")
        adapter=self.query(GENI_QUERY)
        if not adapter: adapter="unavailable"
        require(adapter in ("ready","wrong-driver","address-owned","unavailable"),"ambiguous GENI adapter")
        dt_pin=kernel_pin="unavailable"
        try: dt_pin=dt_gate(self.raw("cat /sys/firmware/fdt"))
        except Stop: pass
        try: kernel_pin=valid_notes(self.raw("cat /sys/kernel/notes"))
        except Stop: pass
        require(self.epoch()==first,"boot or framework changed; discard mixed status")
        return {"epoch":first,"kernel_release":release,"selinux":enforce,
                "identity_interface":available,"pmic_result_before":cached,
                "pci_endpoint":endpoint,"geni_i2c18":adapter,"dt_gate_sha256":dt_pin,
                "kernel_notes_sha256":kernel_pin,"hardware_test":"not requested"}

def verified_lock(path,pin):
    require(bool(pin and DIGEST.fullmatch(pin)),"supply the independent Airbrush lock SHA256")
    try: b=Path(path).read_bytes()
    except OSError: raise Stop("Airbrush lock unavailable")
    require(len(b)<=2<<20 and sha(b)==pin,"Airbrush lock SHA mismatch")
    def pairs(ls):
        r={}
        for k,v in ls:
            require(k not in r,"duplicate lock key");r[k]=v
        return r
    try:
        j=json.loads(b,object_pairs_hook=pairs)
        a=j["airbrush_probe"]
    except (ValueError,KeyError,TypeError):
        raise Stop("candidate has no Airbrush status pin")
    require(isinstance(a,dict) and a.get("scope")=="airbrush-observation-v4" and
            a.get("driver_built_in") is True and
            isinstance(a.get("kernel_release"),str) and RELEASE.fullmatch(a["kernel_release"]),
            "candidate lacks built-in Airbrush status pin")
    for k in ("kernel_notes_sha256","dt_gate_sha256"):
        require(isinstance(a.get(k),str) and DIGEST.fullmatch(a[k]),"missing exact "+k)
    return a

def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--serial", help="optional explicit ADB serial")
    p.add_argument("--airbrush-lock","--candidate-lock",dest="candidate_lock",default=str(ROOT/"airbrush-lock.json"))
    p.add_argument("--airbrush-lock-sha","--candidate-lock-sha",dest="candidate_lock_sha",help="independent Airbrush lock SHA256 (not the Venus candidate lock)")
    # Offline manifest helper: no ADB access.
    p.add_argument("--make-id-pin",nargs=4,metavar=("VMLINUX","IMAGE_OR_GZ","DTB","KERNEL_RELEASE"))
    ns=p.parse_args(argv)
    try:
        if ns.make_id_pin:
            require(not ns.candidate_lock_sha and not ns.serial,
                    "offline pin generation cannot be combined with device status")
            n,i,d,r=ns.make_id_pin
            require(RELEASE.fullmatch(r),"bad release")
            result={"airbrush_probe":{"scope":"airbrush-observation-v4","driver_built_in":True,
                    "kernel_release":r,"kernel_notes_sha256":valid_notes(vmlinux_notes(n,i,r)),
                    "dt_gate_sha256":dt_gate(Path(d).read_bytes())}}
        else:
            require(ns.serial is None or SERIAL.fullmatch(ns.serial),"invalid serial")
            locked=verified_lock(ns.candidate_lock,ns.candidate_lock_sha) if ns.candidate_lock_sha else None
            a=Adb(locate_adb(),ns.serial)
            result=a.inventory()
            if locked:
                result["candidate_pin_matches"]=all(result[k]==locked[k]
                    for k in ("kernel_release","kernel_notes_sha256","dt_gate_sha256"))
            result["hardware_test"]="not performed; physical test not authorized by this tool"
            result["note"]="status only; no PMIC write, enumeration, DDR or DMA; interface is not functionality"
        print(json.dumps(result,sort_keys=True,indent=2))
        if result.get("candidate_pin_matches") is False:
            return 2
        return 0
    except (Stop,OSError) as e:
        print("STOP: "+str(e),file=sys.stderr)
        return 2

if __name__=="__main__":
    sys.exit(main())
