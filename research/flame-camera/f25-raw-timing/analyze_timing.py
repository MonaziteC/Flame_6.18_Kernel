#!/usr/bin/env python3
"""Analyze existing local CSID trace only. Reports cadence/association candidates, never SOE."""
import argparse
import json
import re
import statistics
from pathlib import Path

FIELDS=("vfe","line","wm","csid","rdi","seq","pair","err","vb2_eof_mono",
        "boot_before","boot_after","counter_before","counter_after","sof_curr","sof_prev",
        "eof_curr","eof_prev","candidate_sof","candidate_eof")
CONTIG=5
def parse(lines):
    rows=[]
    for line in lines:
        if "rdi_timing:" not in line:
            continue
        vals=dict((k,int(v)) for k,v in re.findall(r"\b([a-z][a-z0-9_]*)=(-?\d+)\b",line.split("rdi_timing:",1)[1]))
        if not all(f in vals for f in FIELDS):
            raise ValueError("truncated/malformed timing trace row")
        if vals["pair"] not in range(6) or vals["seq"]<0 or vals["seq"]>0xffffffff:
            raise ValueError("invalid status or sequence")
        if vals["boot_after"] < vals["boot_before"] or vals["counter_after"] < vals["counter_before"]:
            raise ValueError("non-monotonic read bracket")
        if vals["err"] and vals["pair"]:
            raise ValueError("read error with nonzero candidate classification")
        rows.append({k:vals[k] for k in FIELDS})
    return rows

def ticks_ns(t):
    # Delta only. Stock CSID QTimer 19.2 MHz == 10000/192 ns/tick.
    return t*10000/192

def key(row):
    return tuple(row[k] for k in ("vfe","line","wm","csid","rdi"))

def summarize(rows, programmed_vts=None):
    # Each observation segment is indexed by actual route and contiguous
    # capture sequence; invalidate transfers on stale/gap/error.
    routes={}
    for row in rows:
        routes.setdefault(key(row),[]).append(row)
    report=[]
    for route,r in routes.items():
        pair_counts={str(k):sum(x["pair"]==k for x in r) for k in range(6)}
        periods=[]; mono_periods=[]; counter_drift=[]; frame_readout=[]; brackets=[]
        candidates=[]; previous=None
        for x in r:
            valid=(x["err"]==0 and x["pair"] in (2,4,5) and
                   0<x["candidate_sof"]<x["candidate_eof"])
            if not valid:
                previous=None
                continue
            candidates.append(x)
            frame_readout.append(ticks_ns(x["candidate_eof"]-x["candidate_sof"]))
            brackets.append(x["boot_after"]-x["boot_before"])
            if (x["pair"]==CONTIG and previous and
                x["seq"]==((previous["seq"]+1)&0xffffffff) and
                x["eof_prev"]==previous["candidate_eof"] and
                x["candidate_sof"]>previous["candidate_sof"] and
                x["vb2_eof_mono"]>previous["vb2_eof_mono"]):
                ft=x["candidate_sof"]-previous["candidate_sof"]
                periods.append(ticks_ns(ft))
                mono_periods.append(x["vb2_eof_mono"]-previous["vb2_eof_mono"])
                if x["counter_before"] and previous["counter_before"] and x["counter_before"]>previous["counter_before"]:
                    # Difference of deltas, not subtraction of absolute clocks.
                    counter_drift.append(ticks_ns((x["counter_before"]-previous["counter_before"])-ft))
            previous=x
        med=lambda v:statistics.median(v) if v else None
        out={"route":dict(zip(("vfe","line","wm","csid","rdi"),route)),
             "rows":len(r),"classification_counts":pair_counts,"coherent_candidate_rows":len(candidates),
             "contiguous_periods":len(periods),"median_csi_frame_period_ns":med(periods),
             "median_vfe_eof_period_ns":med(mono_periods),
             "median_csi_sof_to_eof_ns":med(frame_readout),
             "median_snapshot_bracket_ns":med(brackets),
             "median_host_counter_vs_csi_delta_residual_ns":med(counter_drift),
             "timestamp_is_start_of_exposure":False,
             "note":"CSI frame candidates; not actual VFE association or optical exposure proof. No absolute epoch conversion."}
        if programmed_vts and periods:
            out["constant_programmed_vts_lines"]=programmed_vts
            out["estimated_line_ns_assuming_constant_vts"]=med(periods)/programmed_vts
            out["line_time_caveat"]="Needs independent actual frame length and multiple VTS levels; not applied exposure."
        report.append(out)
    return report
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("trace",type=Path)
    p.add_argument("--vts",type=int,help="optional independently known constant programmed VTS lines for this capture segment")
    a=p.parse_args()
    if a.vts is not None and a.vts<=0: p.error("VTS must be positive")
    rows=parse(a.trace.read_text(errors="strict").splitlines())
    if not rows:p.error("no actual trace events; do not infer timestamp validity")
    print(json.dumps(summarize(rows,a.vts),indent=2))
if __name__=="__main__":main()
