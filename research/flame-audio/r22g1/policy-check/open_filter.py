"""Self-test the observed R22g1 HAL filter and emit an updated copy."""
import sys,subprocess
from pathlib import Path
s=Path(sys.argv[1]).read_bytes()
needle=b'Flame Native playback (route io='
assert s.count(needle)==1
new=s.replace(needle,b'Flame Native playback (open io=-?[0-9]+ dev=(0|0x[0-9a-fA-F]+) flags=(0|0x[0-9a-fA-F]+)( usecase=-?[0-9]+)? ret=-?[0-9]+|route io=')
def run(source):
    awk=source.decode('utf-8-sig').replace('\r','').split("$NativeHalObserver=@'\nawk '\n",1)[1].split("\n}'",1)[0]+'\n}'
    cases=['open io=8 dev=0x2 flags=0 ret=-95 extra-data','open io=13 dev=0x2 flags=0x6 usecase=1 ret=0','open io=29 dev=0x400000 flags=0x104 ret=-95','open io=8 dev=0x2 flags=0 ret=-95','route io=13 dev=0x2 standby=1 ret=0','open io=bad dev=0x2 flags=0 ret=-95']
    lines=''.join('12-14 04:12:25.770 123 456 I A: Flame Native playback '+c+'\n' for c in cases)
    out=subprocess.check_output(['awk',awk],input=lines,text=True)
    assert 'extra-data' not in out and 'bad' not in out
    return [c in out for c in cases[1:]]
assert run(s)==[False,False,False,True,False]
assert run(new)==[True,True,True,True,False]
print('Open success, failure, zero flags, standby and exclusion checks passed')
if len(sys.argv)>2:
    with Path(sys.argv[2]).open('xb') as f:f.write(new)
