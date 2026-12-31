#!/usr/bin/env python3
import contextlib, copy, io, sys
import dt_candidate as d

b=d.FDT(sys.argv[1]); d.check_base(b)
for mode,candidate in zip(("direct","staged"),sys.argv[2:]):
    v=d.FDT(candidate)
    _,extra=d.emit(b,mode)
    d.verify(b,v,mode,extra)
    target=d.DIRECT if mode=="direct" else d.TARGET
    def prop(p,k,x):
        return lambda q:q.nodes[p].__setitem__(k,x)
    tests = [
        ("early enumeration", prop(target if mode=="direct" else d.STAGE,"status",d.strs("okay"))),
        ("secure SID merge", prop(target,"iommus",d.be(v.ph[d.PROVIDERS['smmu']],0x2300,0x60,v.ph[d.PROVIDERS['smmu']],0x2304,0x60))),
        ("FW physical carveout moved", prop(d.MEM,"reg",d.be(0,0x99100000,0,0x500000))),
        ("lower protected aperture lost", prop(d.LOW,"iommu-addresses",d.be(v.ph[target],0,0,0,0x01000000))),
        ("high aperture lost", prop(d.HIGH,"iommu-addresses",d.be(v.ph[target],0,0xe1000000,0,0x10000000))),
        ("MMC X OPP incorrectly routes MX", prop(target,"power-domains",d.be(v.ph[d.PROVIDERS['video']],0,v.ph[d.PROVIDERS['video']],1,v.ph[d.PROVIDERS['video']],2,v.ph[d.PROVIDERS['rpmh']],4))),
        ("old clock domain change", prop(d.PROVIDERS['video'],"required-opps", d.be(0))),
        ("extra encoder child", lambda q:q.nodes.__setitem__(target+"/video-encoder",{"compatible":d.strs("venus-encoder")})),
        ("extra video-firmware child", lambda q:q.nodes.__setitem__(target+"/video-firmware",{})),
        ("old SMMU bypass setting", lambda q:q.nodes[d.PROVIDERS['smmu']].__setitem__("qcom,skip-init",b"")),
        ("old base node property altered", prop("/","model",d.strs("Pixel changed"))),
    ]
    if mode=="staged":
        tests += [("nonidentity staging translation",prop(d.STAGE,"dma-ranges",d.be(0,0,0,1,0,1))),
                  ("wrong parent status",prop(d.STAGE,"status",d.strs("reserved")))]
    for label,mutate in tests:
        q=copy.deepcopy(v); mutate(q)
        try:
            with contextlib.redirect_stdout(io.StringIO()):d.verify(b,q,mode,extra)
        except (AssertionError,KeyError):
            print(f"PASS {mode} rejects {label}")
        else: raise AssertionError(f"accepted {label}")
    print(f"PASS {mode}: {len(tests)} negative mutations rejected")
