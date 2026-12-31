#!/usr/bin/env python3
"""Host-only model of reviewed sleep guard predicates, not actual PS runtime or hardware."""
from pathlib import Path
import re
HERE=Path(__file__).resolve().parent
OUT=(HERE/'Test-R12-Venus.ps1').read_text(); GUARD=(HERE/'SensorGuard.ps1').read_text(); ADAPTER=(HERE/'SensorIntegration.ps1').read_text()
TS=re.compile(r'^\s*(?:<\d+>)?\[\s*(\d+\.\d+)\]\s+(.*)$')
ENTRY=re.compile(r'^PM: suspend entry \(([^)]+)\)$'); EXIT='PM: suspend exit'
ORDER=['after-sleep-1','after-sleep-2','before-gate','after-gate','after-core','after-decoder','after-native']
def rows(text,anchor):
    distinct={}
    for line in text.splitlines():
        m=TS.match(line)
        if m and float(m[1])>anchor and (ENTRY.fullmatch(m[2]) or m[2]==EXIT):distinct[line]=(float(m[1]),m[2])
    pairs=[];pending=None;other=bad=leading=0;seen=False
    for stamp,msg in sorted(distinct.values()):
        e=ENTRY.fullmatch(msg)
        if e:
            if pending:bad+=1
            pending=(stamp,e[1]);seen=True
        elif pending:
            if pending[1]=='s2idle' and stamp>pending[0]:pairs.append((pending[0],stamp))
            else:other+=1
            pending=None
        elif not seen:leading+=1
        else:bad+=1
    return pairs,other,bad,leading,pending is not None
STEP=('failed_prepare','failed_suspend','failed_suspend_late','failed_suspend_noirq','failed_resume','failed_resume_early','failed_resume_noirq')
def qualify(b,a,p,guard=True,manual=True,explicit=False,errors=False):
    pairs,other,bad,leading,pending=p
    if not guard or not manual or errors or b['crash']!=0 or a['crash']!=0 or other or bad or pending or leading>1:return 'STOP'
    if any(a[x]!=b[x] for x in STEP):return 'STOP'
    if a['freeze']<b['freeze'] or a['success']<b['success'] or a['fail']<b['fail'] or a['success']-b['success']>len(pairs)+leading:return 'STOP'
    return 'PASS' if a['success']-b['success']-leading>=1 and pairs else ('UNPROVEN' if explicit else 'STOP')
B={**{x:0 for x in STEP},'success':5,'fail':2,'freeze':2,'crash':0};A=dict(B,success=6)
line1='[ 50.100000] PM: suspend entry (s2idle)';line2='[ 51.100000] PM: suspend exit';P=rows('\n'.join([line1,line2,line1,line2]),50)
assert len(P[0])==1 and qualify(B,A,P)=='PASS'
cross=rows('[ 50.001000] PM: suspend exit\n'+line1+'\n'+line2,50)
assert cross[3]==1 and qualify(B,A,cross,explicit=True)=='UNPROVEN' and qualify(B,dict(A,success=7),cross)=='PASS'
assert qualify(B,B,P)=='STOP' and qualify(B,B,P,explicit=True)=='UNPROVEN'
assert qualify(B,dict(B,fail=3,freeze=3),P,explicit=True)=='UNPROVEN'
assert qualify(B,dict(A,crash=1),P,explicit=True)=='STOP'
for step in STEP:assert qualify(B,dict(A,**{step:1}),P,explicit=True)=='STOP'
assert qualify(B,dict(A,freeze=1),P,explicit=True)=='STOP'
assert qualify(B,dict(A,success=7),P,explicit=True)=='STOP'
assert qualify(B,A,rows(line1,50),explicit=True)=='STOP'
assert qualify(B,A,rows(line1.replace('s2idle','deep')+'\n'+line2,50),explicit=True)=='STOP'
assert qualify(B,A,rows(line1+'\n'+line2,52),explicit=True)=='STOP'
assert qualify(B,A,P,guard=False,explicit=True)=='STOP' and qualify(B,A,P,manual=False,explicit=True)=='STOP'
assert qualify(B,A,P,errors=True,explicit=True)=='STOP'
# Source-specific invariants: no module before sleep; no normal request can
# accept sleep stage; PAUSED is distinct from READY; active time excludes pause.
assert OUT.index('Observe-SleepCycle 1;Observe-SleepCycle 2') < OUT.index('insmod $remote/flame_venus_gate.ko')
assert OUT.index('Pause-R12SensorGuard $sg $Number') < OUT.index('Press Power once') < OUT.index('Resume-R12SensorGuard $sg $script:sleepPause')
assert 'if($sleepCycles -eq 2)' in OUT and 'Need $AllowSleepUnproven.IsPresent' in OUT
assert 'SLEEP_PAUSE_REQUIRED_BEFORE_HARDWARE_STAGES' in GUARD
assert 'guard-sleep-pause-*.json' in GUARD and 'guard-sleep-paused-' in GUARD and 'guard-sleep-pause-response-' not in GUARD
assert 'PREMATURE_SLEEP_RESUME' in GUARD and 'SLEEP_RESUME_DEADLINE' in GUARD and '180000' in GUARD
assert '$script:accepted+=@($j.stage)' in GUARD and '$script:activeObservedMs=$clock.ElapsedMilliseconds-$begin-$script:pausedTotalMs' in GUARD
assert '$end+=[long]$pause.pause_ms;$polls+=2' in GUARD
assert '($report.accepted_stages -join \',\') -ceq \''+','.join(ORDER)+'\'' in ADAPTER
assert 'active_observed_ms -ge (1000*$G.ObserveSeconds)' in ADAPTER
assert ('Need (!$liveEnd.NaturalExit' not in OUT) # exact combined alive+drain predicate is inspected below
assert '$liveWasAlive -and !$liveEnd.NaturalExit -and $liveEnd.DrainComplete' in OUT
assert 'Invoke-R12LocalCodec2' in OUT
assert '633c8df48e1f252a29c977a8387cba90878456e980176c2d04c76e0bebc35c66' in OUT
assert 'FlameR11JointHost.Job' in OUT and 'FlameR12JointHost.Job' not in OUT
print('PASS actual-source gate/order checks and synthetic sleep model cases (not Windows or device).')
