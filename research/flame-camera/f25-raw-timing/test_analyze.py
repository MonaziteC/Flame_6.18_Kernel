import analyze_timing as a

def row(seq, pair, s,e, ps,pe,host, counter,err=0):
    d=dict(vfe=0,line=0,wm=0,csid=0,rdi=0,seq=seq,pair=pair,err=err,
           vb2_eof_mono=host,boot_before=host+100,boot_after=host+200,
           counter_before=counter,counter_after=counter+1,
           sof_curr=s,sof_prev=ps,eof_curr=e,eof_prev=pe,
           candidate_sof=s if not err else 0,candidate_eof=e if not err else 0)
    return "diagnostic trace rdi_timing: "+" ".join(f"{k}={v}" for k,v in d.items())
x=[row(10,2,10000000,10400000,9360000,9760000,1_000_000_000,200000000),
   row(11,5,10640000,11040000,10000000,10400000,1_033_333_333,200640000),
   row(12,5,11280000,11680000,10640000,11040000,1_066_666_666,201280000),
   row(13,0,0,0,0,0,1_100_000_000,201920000,err=-11),
   row(14,5,12560000,12960000,11920000,12320000,1_133_333_333,202560000)]
r=a.summarize(a.parse(x),3136)[0]
assert r["rows"]==5 and r["contiguous_periods"]==2
assert abs(r["median_csi_frame_period_ns"]-33_333_333.333)<0.01
assert r["median_host_counter_vs_csi_delta_residual_ns"]==0
assert r["timestamp_is_start_of_exposure"] is False
try:a.parse(["rdi_timing: seq=1 pair=5"])
except ValueError:pass
else:raise AssertionError("accepted truncated trace")
try:a.parse([x[0].replace("boot_after=1000000200","boot_after=0")])
except ValueError:pass
else:raise AssertionError("accepted inverted host bracket")
print("PASS synthetic trace parser: 2 contiguous 33.333ms candidates, missing read splits chain, malformed/inverted rejected; no SOE result")
