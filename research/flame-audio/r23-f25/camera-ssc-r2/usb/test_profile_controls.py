#!/usr/bin/env python3
"""Negative controls using the actual parsed DTB graph, without changing any artifact."""
from pathlib import Path
from copy import deepcopy
import sys, struct
from verify_profile import *
t=parse(Path(sys.argv[1]).read_bytes())
must(not verify(t),'good compiled DTB did not pass')
amps=bycomp(t,'cirrus,cs35l36')
dwc=next(p for p in bycomp(t,'snps,dwc3') if active(t,p))
dp=bycomp(t,'qcom,sm8150-dp')[0]
con=bycomp(t,'usb-c-connector')[0]
q='/soc@0/phy@88e8000';qp=q+'/ports/port@2/endpoint'; ckey='/sound/speaker-dai-link/codec'
u=lambda i:struct.pack('>I',i)
def bad(k,key,v):
 b=deepcopy(t); b[k][key]=v; errors=verify(b);must(errors,k+'/'+key+' accepted')
 print(k+':'+key,'REJECT',errors[0])
bad(amps[0],'cirrus,boost-peak-milliamp',u(1600))
bad(amps[1],'cirrus,boost-ctl-millivolt',u(4500))
a=t[ckey]['sound-dai'];bad(ckey,'sound-dai',a[4:]+a[:4])
bad(dwc,'maximum-speed',b'high-speed\0')
bad(dwc,'phys',t[dwc]['phys'][:4])
bad(dwc.rsplit('/',1)[0],'google,flame-vbus-status',b'\0'*4)
bad(q,'status',b'disabled\0')
bad(q,'vdda-pll-supply',b'\0'*4)
bad(con+'/ports/port@1/endpoint','remote-endpoint',b'\0'*4)
bad(qp,'remote-endpoint',t[qp]['phandle'])
bad(dp,'status',b'okay\0')
bad(con,'data-role',b'dual\0')
print('12 fail-closed controls passed.')
