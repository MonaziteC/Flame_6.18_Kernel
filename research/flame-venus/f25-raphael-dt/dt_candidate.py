#!/usr/bin/env python3
"""Generate an OFFLINE-only additive DT overlay against the exact R7 DTB.
Never use it as a kernel runtime overlay. Input and source files are read-only.
"""
import argparse, collections, hashlib, struct
from pathlib import Path

PIN = "7aa5cee0b12b462ae85f3a7405096b428fc087c96f7650fabfe949a99c93f05d"
SOC = "/soc@0"
STAGE = SOC + "/flame-venus-stage"
TARGET = STAGE + "/video-codec@aa00000"
DIRECT = SOC + "/video-codec@aa00000"
MEM = "/reserved-memory/memory@99000000"
LOW, HIGH = "/reserved-memory/flame-venus-iova-low", "/reserved-memory/flame-venus-iova-high"
PROVIDERS = dict(gcc=SOC+"/clock-controller@100000", video=SOC+"/clock-controller@ab00000",
                 smmu=SOC+"/iommu@15000000", rpmh=SOC+"/rsc@18200000/power-controller",
                 mmss=SOC+"/interconnect@1740000", mc=SOC+"/interconnect@163a000",
                 gem=SOC+"/interconnect@9680000", cfg=SOC+"/interconnect@1500000")
OPPS = [(200000000,2,48),(240000000,3,64),(338000000,4,128),
        (365000000,5,192),(444000000,7,256),(533000000,10,384)]
class FDT:
    def __init__(self,p):
        self.raw=Path(p).read_bytes()
        magic,total,stroff,stringoff,rsvmap,version,last,cpuid,stringsize,structsize=struct.unpack_from(">10I",self.raw)
        assert magic==0xd00dfeed and total==len(self.raw) and version>=17
        self.reserve=[]; at=rsvmap
        while True:
            a,n=struct.unpack_from(">2Q",self.raw,at); at+=16
            if (a,n)==(0,0): break
            self.reserve.append((a,n))
        self.nodes={}; pending=[]; pos=stroff
        while pos<stroff+structsize:
            token=struct.unpack_from(">I",self.raw,pos)[0]; pos+=4
            if token==1:
                stop=self.raw.index(0,pos); name=self.raw[pos:stop].decode(); pos=(stop+4)&~3
                pending.append(name); path="/".join(pending) or "/"
                assert path not in self.nodes; self.nodes[path]={}
            elif token==2: pending.pop()
            elif token==3:
                n,off=struct.unpack_from(">2I",self.raw,pos); pos+=8
                name=self.raw[stringoff+off:self.raw.index(0,stringoff+off)].decode()
                path="/".join(pending) or "/"
                assert name not in self.nodes[path]
                self.nodes[path][name]=self.raw[pos:pos+n]; pos=(pos+n+3)&~3
            elif token==4: continue
            elif token==9: break
            else: raise ValueError(f"bad token {token:x}")
        assert not pending
        self.ph={p:cells(d["phandle"])[0] for p,d in self.nodes.items() if "phandle" in d}
        assert len(set(self.ph.values()))==len(self.ph)
        self.byph={n:p for p,n in self.ph.items()}
    def prop(self,p,k): return self.nodes[p][k]
    def assertprop(self,p,k,v): assert self.prop(p,k)==v,(p,k,self.nodes[p].get(k),v)
def cells(raw):
    assert len(raw)%4==0
    return list(struct.unpack(">"+str(len(raw)//4)+"I",raw))
def be(*ints): return struct.pack(">"+str(len(ints))+"I",*ints)
def strs(*values): return ("\0".join(values)+"\0").encode()
def opppath(n): return PROVIDERS["rpmh"]+f"/opp-table/opp{n}"
def sha(raw): return hashlib.sha256(raw).hexdigest()
def check_base(b):
    assert sha(b.raw)==PIN, "R7 DTB SHA mismatch; no opportunistic rebasing"
    check_layout(b)

def check_layout(b):
    b.assertprop("/","model",strs("Google Pixel 4"))
    b.assertprop("/","qcom,msm-id",be(339,0x20000))
    b.assertprop("/","qcom,board-id",be(0x61e05,0))
    b.assertprop(SOC,"compatible",strs("simple-bus"))
    b.assertprop(SOC,"#address-cells",be(2)); b.assertprop(SOC,"#size-cells",be(2))
    assert b.prop(SOC,"ranges")==b.prop(SOC,"dma-ranges")==be(0,0,0,0,0x10,0)
    b.assertprop(MEM,"reg",be(0,0x99000000,0,0x500000))
    b.assertprop(MEM,"no-map",b"")
    assert DIRECT not in b.nodes and STAGE not in b.nodes
    assert all(not p.endswith("/video-codec@aa00000") for p in b.nodes)
    b.assertprop(PROVIDERS["smmu"],"#iommu-cells",be(2))
    assert "qcom,skip-init" not in b.nodes[PROVIDERS["smmu"]]
    for p in PROVIDERS.values(): assert p in b.nodes
    for hz,n,level in OPPS: b.assertprop(opppath(n),"opp-level",be(level))
    # Compare masked SID sets against every existing device. No overlap permitted.
    n=b.ph[PROVIDERS["smmu"]]
    for p,d in b.nodes.items():
        if "iommus" not in d: continue
        ks=collections.deque(cells(d["iommus"]))
        while ks:
            ph=ks.popleft()
            provider=b.byph[ph]
            count=cells(b.prop(provider,"#iommu-cells"))[0]
            args=[ks.popleft() for _ in range(count)]
            if ph==n:
                assert len(args)==2
                sid,mask=args
                assert ((sid ^ 0x2300) & ~(mask | 0x60)) != 0,(p,hex(sid),hex(mask))
def emit(b,mode):
    added={}; fragments=[]
    def ref(p):
        if p in b.ph: return f"0x{b.ph[p]:x}"
        if p not in added:
            label=f"base_ref_{len(added)}"; added[p]=label
            fragments.append(f'fragment@{len(fragments)} {{ target-path = "{p}"; {label}: __overlay__ {{ }}; }};')
        return "&"+added[p]
    fw=ref(MEM)
    opp={hz:ref(opppath(n)) for hz,n,_ in OPPS}
    ph={name:ref(p) for name,p in PROVIDERS.items()}
    def fragment(path,body):
        fragments.append(f'fragment@{len(fragments)} {{ target-path = "{path}"; __overlay__ {{\n{body}\n}}; }};')
    fragment("/reserved-memory",'''        #address-cells = <2>;
        #size-cells = <2>;
        flame_venus_low: flame-venus-iova-low {
            iommu-addresses = <&flame_venus 0 0 0 0x25800000>;
        };
        flame_venus_high: flame-venus-iova-high {
            iommu-addresses = <&flame_venus 0 0xe0000000 0 0x20000000>;
        };''')
    opplist="\n".join(f'''            opp-{hz} {{
                opp-hz = /bits/ 64 <{hz}>;
                required-opps = <{ref_}>;
            }};''' for hz,ref_ in opp.items())
    device=f'''        flame_venus: video-codec@aa00000 {{
            compatible = "qcom,sm8150-venus";
            status = "{'okay' if mode=='staged' else 'disabled'}";
            reg = <0 0x0aa00000 0 0x100000>;
            interrupts = <0 174 4>;
            power-domains = <{ph['video']} 0>, <{ph['video']} 1>,
                            <{ph['video']} 2>, <{ph['rpmh']} 9>;
            power-domain-names = "venus", "vcodec0", "cvp", "mmcx";
            operating-points-v2 = <&flame_venus_opp>;
            clocks = <{ph['gcc']} 195>, <{ph['gcc']} 193>, <{ph['gcc']} 194>,
                     <{ph['video']} 4>, <{ph['video']} 2>, <{ph['video']} 3>, <{ph['video']} 0>;
            clock-names = "iface", "vcodec0_bus", "cvp_bus", "core", "vcodec0_core", "cvp_core", "bus";
            resets = <{ph['gcc']} 29>, <{ph['video']} 0>, <{ph['gcc']} 30>, <{ph['gcc']} 31>;
            reset-names = "bus", "core", "vcodec0", "cvp";
            iommus = <{ph['smmu']} 0x2300 0x60>;
            memory-region = <{fw}>, <&flame_venus_low>, <&flame_venus_high>;
            firmware-name = "venus.mdt";
            interconnects = <{ph['mmss']} 7 0 {ph['mc']} 1 0>,
                            <{ph['gem']} 0 0 {ph['cfg']} 50 0>;
            interconnect-names = "video-mem", "cpu-cfg";
            video-decoder {{
                compatible = "venus-decoder";
            }};
            flame_venus_opp: opp-table {{
                compatible = "operating-points-v2";
{opplist}
            }};
        }};'''
    if mode=="staged":
        device='''        flame-venus-stage {
            compatible = "simple-bus";
            status = "disabled";
            #address-cells = <2>;
            #size-cells = <2>;
            ranges;
            dma-ranges;
'''+device+"\n        };"
    fragment(SOC,'''        #address-cells = <2>;
        #size-cells = <2>;
'''+device)
    return '/dts-v1/;\n/plugin/;\n/ {\n'+"\n".join(fragments)+"\n};\n",added

def verify(b,v,mode,added):
    target=TARGET if mode=="staged" else DIRECT
    assert b.reserve==v.reserve
    new=set(v.nodes)-set(b.nodes)
    expected={target,target+"/video-decoder",target+"/opp-table",LOW,HIGH}
    expected|={target+f"/opp-table/opp-{freq}" for freq,_,_ in OPPS}
    if mode=="staged": expected.add(STAGE)
    assert new==expected,(sorted(new-expected),sorted(expected-new))
    assert set(b.nodes)<=set(v.nodes)
    for p,d in b.nodes.items():
        d2=dict(v.nodes[p])
        if p in added:
            assert "phandle" in d2 and "phandle" not in d
            d2.pop("phandle")
        assert d==d2,(p, sorted(set(d)|set(d2)))
    # No live path to child at boot: direct disabled; stage disabled. No other
    # compatible Venus node, no graph or secure/encoder child anywhere in addition.
    v.assertprop(target,"status",strs("okay" if mode=="staged" else "disabled"))
    if mode=="staged":
        v.assertprop(STAGE,"status",strs("disabled"))
        v.assertprop(STAGE,"compatible",strs("simple-bus"))
        v.assertprop(STAGE,"#address-cells",be(2)); v.assertprop(STAGE,"#size-cells",be(2))
        v.assertprop(STAGE,"ranges",b""); v.assertprop(STAGE,"dma-ranges",b"")
    ph={name:v.ph[path] for name,path in PROVIDERS.items()}
    def t(k,val): v.assertprop(target,k,val)
    t("compatible",strs("qcom,sm8150-venus")); t("reg",be(0,0xaa00000,0,0x100000))
    t("interrupts",be(0,174,4)); t("iommus",be(ph["smmu"],0x2300,0x60))
    t("firmware-name",strs("venus.mdt"))
    t("memory-region",be(v.ph[MEM],v.ph[LOW],v.ph[HIGH]))
    v.assertprop(LOW,"iommu-addresses",be(v.ph[target],0,0,0,0x25800000))
    v.assertprop(HIGH,"iommu-addresses",be(v.ph[target],0,0xe0000000,0,0x20000000))
    assert "reg" not in v.nodes[LOW] and "reg" not in v.nodes[HIGH]
    t("clock-names",strs("iface","vcodec0_bus","cvp_bus","core","vcodec0_core","cvp_core","bus"))
    t("clocks",be(ph['gcc'],195,ph['gcc'],193,ph['gcc'],194,ph['video'],4,ph['video'],2,ph['video'],3,ph['video'],0))
    t("reset-names",strs("bus","core","vcodec0","cvp"))
    t("resets",be(ph['gcc'],29,ph['video'],0,ph['gcc'],30,ph['gcc'],31))
    t("power-domain-names",strs("venus","vcodec0","cvp","mmcx"))
    t("power-domains",be(ph['video'],0,ph['video'],1,ph['video'],2,ph['rpmh'],9))
    t("interconnect-names",strs("video-mem","cpu-cfg"))
    t("interconnects",be(ph['mmss'],7,0,ph['mc'],1,0,ph['gem'],0,0,ph['cfg'],50,0))
    t("operating-points-v2",be(v.ph[target+"/opp-table"]))
    v.assertprop(target+"/video-decoder","compatible",strs("venus-decoder"))
    for freq,num,level in OPPS:
        p=target+f"/opp-table/opp-{freq}"
        v.assertprop(p,"opp-hz",struct.pack(">Q",freq))
        v.assertprop(p,"required-opps",be(v.ph[opppath(num)]))
        v.assertprop(opppath(num),"opp-level",be(level))
    print(f"PASS {mode}: {len(b.nodes)} unchanged original nodes, {len(new)} additive nodes, {len(added)} missing base phandle(s) assigned; SHA256 {sha(v.raw)}")
    print(f"Target {target}, one NS SID/mask non-overlapping; [0x25800000,0xe0000000) IOVA; fixed 0x99000000+5MiB firmware; 6 MMCX OPPs")
def main():
    p=argparse.ArgumentParser(); p.add_argument("base"); p.add_argument("mode",choices=["direct","staged"])
    sp=p.add_mutually_exclusive_group(required=True); sp.add_argument("--emit"); sp.add_argument("--verify")
    a=p.parse_args(); base=FDT(a.base); check_base(base)
    source,added=emit(base,a.mode)
    if a.emit: Path(a.emit).write_text(source)
    else: verify(base,FDT(a.verify),a.mode,added)
if __name__=="__main__": main()
