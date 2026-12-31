#!/usr/bin/env python3
"""Build a PRIVATE review-only C++ profile from authentic same-unit captures.
This tool intentionally never turns on capability=RAW. A reviewer must audit
source, evidence, generated header and physical pipeline, then explicitly set
the three gate booleans in their isolated build. Synthetic tests are not proof.
"""
import argparse, hashlib, json, math, re
from pathlib import Path

def require(test,msg):
    if not test: raise ValueError(msg)
def evidence(doc,key,base):
    r=doc[key]
    p=(base/r["path"]).resolve()
    require(p.is_file(),f"Missing {key} evidence")
    require(re.fullmatch(r"[a-f0-9]{64}",r["sha256"]) is not None,"Invalid evidence digest")
    require(hashlib.sha256(p.read_bytes()).hexdigest()==r["sha256"],f"{key} evidence hash mismatch")
    return r["sha256"]
def number(x,lo,hi):
    require(type(x) in (int,float) and math.isfinite(x) and lo<=x<=hi,"invalid number")
    return repr(x) if type(x)==float else str(x)
def matrix(x):
    require(len(x)==9,"invalid matrix count")
    vals=[]
    for item in x:
        require(len(item)==2 and all(type(v)==int for v in item) and
                -2147483648<=item[0]<=2147483647 and 1<=item[1]<=2147483647,
                "invalid rational")
        vals.append("{%d,%d}"%tuple(item))
    return "{{"+",".join(vals)+"}}"
def pair(x,f):
    require(len(x)==2,"expected pair")
    return "{{"+",".join(f(i) for i in x)+"}}"
def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("reference",type=Path)
    ap.add_argument("same_unit_evidence_json",type=Path)
    ap.add_argument("--out",type=Path,required=True)
    a=ap.parse_args()
    if a.out.exists(): raise FileExistsError(a.out)
    ref=json.loads(a.reference.read_text())
    u=json.loads(a.same_unit_evidence_json.read_text())
    require(ref["model"]=="Flame IMX363 wide" and ref["unitCalibrationVerified"] is False and
            ref["pipelineVerified"] is False,"wrong reference")
    require(u["model"]=="Flame IMX363 wide" and u["schema"]==1 and
            u["source"] in ("same-device-stock-camera2","same-device-lab-calibration"),
            "same-device evidence required")
    digest=evidence(u,"calibration_evidence",a.same_unit_evidence_json.parent)
    pipelineDigest=evidence(u,"pipeline_evidence",a.same_unit_evidence_json.parent)
    require(u["raw_format"]=="RAW16-low10" and u["geometry"]==[4032,3024],"wrong RAW transport")
    require(u["illuminants"]==ref["referenceIlluminants"]==[21,17],"illumination mismatch")
    require(u["white"]==1023,"unverified RAW sample white code")
    black=u["black_r_gr_gb_b"]
    require(len(black)==4 and all(type(i)==int and 0<=i<1023 for i in black),"black levels")
    w,h=u["shading_size"]
    require(type(w)==int and type(h)==int and 2<=w<=64 and 2<=h<=64,"shading geometry")
    maps=u["shading_maps"]
    require(len(maps)==2 and all(len(x)==w*h*4 for x in maps),"shading mesh length")
    require(any(x>1.05 for plane in maps for x in plane),"unmeasured identity shading meshes")
    shading="{{"+",".join("std::vector<float>{"+",".join(number(v,1,32)+"f" if isinstance(v,float) else number(v,1,32)+".0f" for v in plane)+"}" for plane in maps)+"}}"
    gains=pair(u["measured_awb_gains_rb"],lambda x:pair(x,lambda v:number(v,1e-6,32)))
    hot=u["measured_hot_pixels_active_xy"]
    require(isinstance(hot,list) and len(hot)<=4096 and all(isinstance(x,list) and
            len(x)==2 and all(type(v)==int for v in x) and 0<=x[0]<4032 and 0<=x[1]<3024
            for x in hot),"invalid measured defect map")
    hot=sorted(hot,key=lambda xy:xy[1]*4032+xy[0])
    require(len({tuple(x) for x in hot})==len(hot),"duplicate defect map coordinate")
    hot_cpp="std::vector<int32_t>{"+",".join(str(v) for xy in hot for v in xy)+"}"
    noise=ref["noise"]
    require(len(noise)==4 and all(len(row)==4 for row in noise),"noise model")
    noise=" {{"+",".join("{{"+",".join(number(v,-1,1) for v in row)+"}}" for row in noise)+"}}"
    iso=number(ref["iso100Gain"],1e-6,32)
    calibration=pair(u["calibration_transform"],matrix)
    # color/forward are derived by the exact original stock matrix arithmetic;
    # retain both illuminants and verified same-unit calibration transform.
    color=pair(ref["color"],matrix); forward=pair(ref["forward"],matrix)
    green=number(u["green_split"],1,8)
    if "." not in green and "e" not in green.lower():green+=".0"
    min_frame=number(u["measured_concurrent_min_frame_duration_ns"],1,10**12)
    stall=number(u["measured_raw_stall_duration_ns"],0,10**12)
    require(type(u["measured_concurrent_min_frame_duration_ns"])==int and
            type(u["measured_raw_stall_duration_ns"])==int,"timings must be integer nanoseconds")
    # All booleans explicitly false. A valid JSON/evidence digest does not prove
    # that the claims or measurement quality are sufficient.
    data=f'''/* PRIVATE generated review-only profile. Do not publish.
 * calibration evidence sha256={digest}
 * physical pipeline evidence sha256={pipelineDigest}
 */
#pragma once
#include "flame_raw_profile.h"
namespace flame::raw {{
inline const Profile kProfile{{
    false, false, false, // explicit reviewer approval still required
    {min_frame}, {stall},
    {iso},
    {{{','.join(map(str,black))}}},
    1023,
    {green}f,
    {noise},
    {{21,17}},
    {color},
    {forward},
    {calibration},
    {w}, {h},
    {shading},
    {gains},
    true, // measured defect-map field present; unit proof still disabled above
    {hot_cpp}
}};
}}
'''
    a.out.write_text(data)
    print("Review header generated; all three evidence/physical gates remain disabled.")
if __name__=="__main__":main()
