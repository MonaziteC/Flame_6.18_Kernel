"""Read only the saved airbrush-identify.json. No hardware or authorization."""
import json,sys
from pathlib import Path

def explain(r):
    issues=[]
    pre=r.get("preflight","")
    if pre!="preflight 0 stage=cold-preparation-admissible":
        issues.append(pre or r.get("identity_admission","no preflight"))
    if r.get("actual_identity_result"):
        issues.append(r["actual_identity_result"])
    pads=r.get("pin_state") or {}
    for name in ("pon","intb","perst","ready","fw"):
        p=pads.get(name)
        if not p:
            issues.append(name+": no snapshot")
            continue
        def bound(key,allowed):
            v=p.get(key)
            if type(v)!=int or v not in allowed:
                issues.append(f"{name}.{key}={v} expected {allowed}")
        bound("rc",[0])
        if p.get("rc")!=0:continue
        if name in ("pon","intb"):
            bound("mux",[0]);bound("drive",range(8))
            bound("oe",[0,1] if name=="pon" else [0])
            bound("pull",range(2 if name=="pon" else 4))
            for k in ("latch","sample"):bound(k,[0] if name=="pon" else [0,1])
        else:
            bound("type",[16]);bound("subtype",range(16,20))
            bound("mode",[0] if name=="ready" else [0,1])
            for k in ("source","dtest"):bound(k,[0])
            bound("enable",[0,1]);bound("status",[0] if p.get("enable") else [0,1])
            if name=="fw":continue
            limit={16:1,17:2,18:2,19:3}.get(p.get("subtype"),0)
            bound("vin",range(limit));bound("pull",range(6))
            if name=="ready" and limit<2:issues.append("ready.subtype lacks second source")
            if name=="perst":
                d=p.get("drive")
                if type(d)!=int or not 0<=d<=255 or d&48 or not d&3:
                    issues.append(f"perst.drive={d} unknown buffer/strength")
    return issues

if __name__=="__main__":
    print("Offline observations only. No power or retry authorization.")
    print(*explain(json.loads(Path(sys.argv[1]).read_text(encoding="utf-8-sig"))),sep="\n")
