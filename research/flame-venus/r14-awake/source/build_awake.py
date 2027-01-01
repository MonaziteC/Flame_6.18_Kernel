"""Reproducible R14 host-only add-on against precisely the released R13 kit."""
import argparse
import hashlib
from pathlib import Path
import zipfile


def sha(data): return hashlib.sha256(data).hexdigest()
def sub(s,a,b,n=1):
    if s.count(a)!=n: raise ValueError(f"source anchor count {s.count(a)} != {n}: {a}")
    return s.replace(a,b)
def cut(s,a,b,insert=''):
    if s.count(a)!=1 or s.count(b)!=1:raise ValueError((a,b))
    return s[:s.index(a)]+insert+s[s.index(b,s.index(a)):]

def build(kit,out):
    pins={'Test-R13-Venus.ps1':'21ce8cbe631b194e5321e8c6a506d8a9814abf074b6026fffeddd9453d81c9b3','SensorGuard.ps1':'0729d9cb08090da5186eda29e99d0af69d8f1a0ca7d02357b2bd06690fb07420','SensorIntegration.ps1':'7b89cde77c636d4c50cce478861b282fe3e097c1e9867c6693638cc01a784102','C2/LocalCodec2.ps1':'74300056a05b96f6be9f18a2c33e6cdd76530471cfe05fabc492e87b8d5cda8b'}
    with zipfile.ZipFile(kit) as z:
        scripts={}
        for n,h in pins.items():
            data=z.read('Flame-R13/'+n)
            if sha(data)!=h:raise ValueError(f'wrong released input {n}')
            scripts[n]=data.decode()
        native=z.read('Flame-R13/Venus/Probe-Venus.ps1')
        if sha(native)!='f8f36c41a0638174d4457f2c071f1e905a4f41ef4fc5928663f43af2d715f817':raise ValueError('wrong native child input')
        native=native.decode()
    run,guard,integ,c2=scripts.values()
    old="after-sleep-1,after-sleep-2,before-gate,after-gate,after-core,after-decoder,after-native"
    new="before-gate,after-gate,after-core,after-decoder,before-native-open,after-native,before-local-c2-open,after-codec2"
    og=old.replace(",","','"); ng=new.replace(",","','")
    guard=sub(guard,og,ng)
    guard=cut(guard,"function Guard-SleepPause {","function Guard-Requests")
    guard=sub(guard," Need ($accepted.Count -ge 2) 'SLEEP_PAUSE_REQUIRED_BEFORE_HARDWARE_STAGES'"," Need ($script:pausedTotalMs -eq 0 -and !$script:sleepPauseNonce) 'AWAKE_GUARD_UNEXPECTED_PAUSE'")
    guard=cut(guard,"  if($Guard){\n   $pause=Guard-SleepPause","  if($Guard -and (Guard-Requests")
    guard=sub(guard," Need ($pending.Count -le 1) 'CONCURRENT_GUARD_REQUESTS'"," Need (@(Get-ChildItem -LiteralPath $OutputDir -Filter 'guard-sleep-*.json' -File).Count -eq 0) 'SLEEP_MARKER_INVALID_IN_AWAKE_MODE'\n Need ($pending.Count -le 1) 'CONCURRENT_GUARD_REQUESTS'")
    integ=cut(integ,"function Pause-R13SensorGuard(","function Request-R10SensorStage(")
    integ=sub(integ,og,ng);integ=sub(integ,old,new)
    integ=sub(integ,"$report.passive_sleep_pause_ms -gt 0","$report.passive_sleep_pause_ms -eq 0")
    c2=sub(c2,"[FlameR11JointHost.Job]::ReadText","[FlameR13JointHost.Job]::ReadText",2)
    c2=sub(c2,"$cmd=@('shell',$Executable","Request-R10SensorStage $sg 'before-local-c2-open'\n Need-Awake 'dispatch-local-c2'\n $cmd=@('shell',$Executable")
    # All new helper bytes are pinned+held in addition to ALL original kit pins.
    helpers={'R14Awake/SensorGuard.ps1':guard,'R14Awake/SensorIntegration.ps1':integ,'R14Awake/LocalCodec2.ps1':c2}
    guardlines=[]
    for n,s in helpers.items():
        b=s.encode(); h=sha(b)
        guardlines.append(" $path=Join-Path $root '%s';$g=Open-ExactFile $path '%s' %d;$guards+=[pscustomobject]@{Stream=$g;Path=$path;Hash='%s'}"%(n,h,len(b),h))
    run=sub(run,"# UNFINALIZED source template: R13 joint-only run. Exact signed firmware and actual release gates.","# R14 host-only, awake hardware qualification of the unchanged R13 kit. No sleep/PM qualification.")
    run=sub(run,"[ValidateSet('Joint')][string]$Mode='Joint'", "[ValidateSet('Awake')][string]$Mode='Awake'")
    run=sub(run," [switch]$ProcessedCamera,\n [switch]$AllowSleepUnproven"," [switch]$ProcessedCamera")
    run=run.replace("$Mode -ceq 'Joint'","$Mode -ceq 'Awake'").replace("$Mode -cne 'Joint'","$Mode -cne 'Awake'").replace("only in Joint mode","only in Awake mode")
    run=sub(run,"'R13-Venus-'+$Mode","'R14-Venus-'+$Mode")
    run=sub(run,"$sleepRecords=@();$sleepPause=$null","$pmBaseline=$null")
    run=cut(run,"function Sleep-GuardPassive{","function Need-Awake")
    pm=r"""function Assert-AwakePM($Baseline,$Sample){
 foreach($k in @('mem_sleep','pm_test','success','fail','failed_freeze','failed_prepare','failed_suspend','failed_suspend_late','failed_suspend_noirq','failed_resume','failed_resume_early','failed_resume_noirq','slpi_crash_count')){
  Need ($null -ne $Baseline -and $null -ne $Sample -and $null -ne $Baseline.PSObject.Properties[$k] -and $null -ne $Sample.PSObject.Properties[$k]) "Missing awake counter or configuration: $k"
  Need ($Sample.$k -ceq $Baseline.$k) "New PM transition or failure during awake run: $k $($Baseline.$k) -> $($Sample.$k). STOP; no retry"
 }
}
function Need-Awake([string]$Label){
 $w=Read-WakeState $Label $true
 Need ($w.code -eq 0 -and $w.state -ceq 'Awake' -and $w.changing -ceq 'false' -and $w.keyguard -ceq 'UNRESTRICTED') "Keep screen awake and unlocked for $Label; missing state is not PASS"
 if($null -ne $script:pmBaseline){$sample=Suspend-Counters $Label;Assert-AwakePM $script:pmBaseline $sample}
}
"""
    run=cut(run,"function Need-Awake","function Suspend-Counters",pm)
    run=cut(run,"function Suspend-Rows","function Gate-Ready")
    line=next(x for x in run.splitlines() if "printf \"mem_sleep=" in x)
    run=sub(run,line,line.replace('"',''))
    run=sub(run," Need ((A @('get-state')", "\n".join(guardlines)+"\n Need ((A @('get-state')")
    run=sub(run,"Step 'Joint: two real sleep/wake checks BEFORE any Venus module. Then awake native Venus, local Codec2, motion and optional processed Camera2.'","Step 'Awake-only: keep screen ON and the phone UNLOCKED until completion; use it to prevent the screen timing out. No sleep test or power-management fix is claimed.'")
    run=sub(run,"  . (Join-Path $root 'SensorIntegration.ps1')","  . (Join-Path $root 'R14Awake/SensorIntegration.ps1')")
    run=sub(run,"$sg=Start-R10SensorGuard (Join-Path $root 'SensorGuard.ps1')","$sg=Start-R10SensorGuard (Join-Path $root 'R14Awake/SensorGuard.ps1')")
    run=sub(run,". (Join-Path $root 'C2/LocalCodec2.ps1')",". (Join-Path $root 'R14Awake/LocalCodec2.ps1')")
    run=sub(run,"sensor observation and verify real SSC table/identity; sleep test and native/C2 share this real observation window.","sensor observation: verify exact SSC table, HAL and same boot continuously during awake native/C2.")
    run=sub(run," Step 'Close all camera/video clients.", """ $stage='awake-baseline'
 Check-Hash '/sys/kernel/notes' '7c87048ec0dd76e991214297b8edc3863bef2a67eae7594275f8c0d6b3d96f39'
 Need-Awake 'initial'
 $script:pmBaseline=Suspend-Counters 'baseline'
 $script:pmBaseline|ConvertTo-Json|Set-Content -LiteralPath (Join-Path $run 'awake-pm-baseline.json') -Encoding UTF8
 Step 'Close all camera/video clients.""")
    run=sub(run," if($stage -ceq 'local-codec2'){Need-Awake 'local-c2-current'}"," if($null -ne $script:pmBaseline){Need-Awake ('healthy-'+$stage)}")
    run=sub(run,"before-sleep-dmesg","before-awake-dmesg")
    run=sub(run,"pre-sleep printk","pre-awake printk")
    run=cut(run," $stage='sensor-suspend'"," $stage='pre-enumeration'\n [void](S", """ $stage='awake-pre-enumeration'
 [ordered]@{scope='no physical sleep requested';status='NOT_TESTED';cycles=@()}|ConvertTo-Json -Depth 4|Set-Content -LiteralPath (Join-Path $run 'sensor-sleep.json') -Encoding UTF8
 Healthy;No-Early;Need-Awake 'pre-enumeration';Check-Alerts 'awake-pre-enumeration'
""")
    # Compare strictly after the printed baseline for PM; ring buffer includes older history.
    pm_regex=r"PM:.*(?:dpm_run_callback\(\):.*returns -[0-9]+|failed to (?:suspend|resume): error -[0-9]+)|error:.*(?:suspend|resume).*failed|Flame SEE sleepstate (?:clear|set) failed:|\bPM: suspend (?:entry\s*\(|exit\b)"
    run=sub(run,'  if($t.Success -and [double]::Parse($t.Groups[1].Value,[Globalization.CultureInfo]::InvariantCulture) -ge $start -and',
'''  if($t.Success -and [double]::Parse($t.Groups[1].Value,[Globalization.CultureInfo]::InvariantCulture) -gt $start -and $line -match 'REGEX'){$alerts+=$line;continue}
  if($t.Success -and [double]::Parse($t.Groups[1].Value,[Globalization.CultureInfo]::InvariantCulture) -ge $start -and'''.replace('REGEX',pm_regex))
    run=sub(run," [void](A @('shell',\"insmod $remote/flame_venus_gate.ko", " Need-Awake 'dispatch-gate'\n [void](A @('shell',\"insmod $remote/flame_venus_gate.ko")
    run=sub(run," [void](A @('shell',\"insmod $remote/venus-core.ko"," Need-Awake 'dispatch-core'\n [void](A @('shell',\"insmod $remote/venus-core.ko")
    run=sub(run," [void](A @('shell',\"insmod $remote/venus-dec.ko"," Need-Awake 'dispatch-decoder'\n [void](A @('shell',\"insmod $remote/venus-dec.ko")
    run=cut(run,"  # Manual stimuli and processed Camera2","  if($ProcessedCamera){","""  Need ($localC2Status -ceq 'PASS_LOCAL_CODEC2_24') 'Private Codec2 real proof missing'
  Request-R10SensorStage $sg 'after-codec2'
  # Sensor identities and table monitored; independent physical motion and sleep not tested.
""")
    run=sub(run,"$sensorStatus='PASS_OBSERVED_WINDOW'","$sensorStatus='PASS_AWAKE_OBSERVED_WINDOW'")
    run=sub(run,"'R13 qualification mode='","'R14 host qualification of R13, mode='")
    run=sub(run,"@{status='STOP';scope=$Mode;native_status=$nativeStatus", "@{status='STOP';reason=$_.Exception.Message;scope=$Mode;native_status=$nativeStatus")
    # The child must check the actual boundary after its own snapshots/staging.
    # Share only selected read-only production functions, no hardware mock/fixture.
    def defs(body,start,end):return body[body.index(start):body.index(end,body.index(start))]
    insert=(Path(__file__).parent/'native_boundary.inc.ps1').read_text()+"\n"+defs(integ,'function Read-GuardJson','function Start-R10SensorGuard')+defs(run,'function Read-WakeState','function Gate-Ready')
    native=sub(native,"    [switch]$Discover,", "    [Parameter(Mandatory=$true)][ValidatePattern('^[1-9][0-9]{0,9}$')][string]$ExpectedGuardPid,\n    [Parameter(Mandatory=$true)][long]$ExpectedGuardTicks,\n    [Parameter(Mandatory=$true)][guid]$ExpectedBoot,\n    [switch]$Discover,")
    native=sub(native,'function Snapshot',insert+'function Snapshot')
    native=sub(native,"$binary=Join-Path $PSScriptRoot 'venus_probe'","$assetRoot=Join-Path (Split-Path -Parent $PSScriptRoot) 'Venus'\n$binary=Join-Path $assetRoot 'venus_probe'")
    native=sub(native,"$fixture=Join-Path $PSScriptRoot 'fixture.h264'","$fixture=Join-Path $assetRoot 'fixture.h264'")
    native=sub(native,"    # Atomically commit a host-side gate.", """    if($boot -cne $ExpectedBoot.ToString()){throw 'Original parent epoch changed; STOP before native open'}
    $runDir=Split-Path -Parent $LogRoot
    $guardDir=Join-Path $runDir 'sensor-guard'
    $script:pmBaseline=Read-GuardJson (Join-Path $runDir 'awake-pm-baseline.json')
    Need ($null -ne $script:pmBaseline) 'Parent PM baseline unavailable; STOP'
    Wait-ActualNativeGuard $guardDir $boot $ExpectedGuardPid $ExpectedGuardTicks
    Need-Awake 'actual-native-dispatch'
    if(!(Same-Boot $boot)){throw 'Boot changed at native dispatch'}
    # Atomically commit a host-side gate.""")
    run=sub(run,"-File (Join-Path $root 'Venus/Probe-Venus.ps1') -Serial $Serial","-File (Join-Path $root 'R14Awake/Probe-Venus.ps1') -ExpectedGuardPid $systemPid -ExpectedGuardTicks $systemStart -ExpectedBoot $boot -Serial $Serial")
    n='R14Awake/Probe-Venus.ps1';b=native.encode();h=sha(b);helpers[n]=native
    line=" $path=Join-Path $root '%s';$g=Open-ExactFile $path '%s' %d;$guards+=[pscustomobject]@{Stream=$g;Path=$path;Hash='%s'}"%(n,h,len(b),h)
    run=sub(run," Need ((A @('get-state')",line+"\n Need ((A @('get-state')")
    outputs=dict(helpers,**{'Test-R14-Venus-Awake.ps1':run})
    for n,s in outputs.items():
        dest=out/n;dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(s.encode())
    return {n:sha(s.encode()) for n,s in outputs.items()}

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('kit',type=Path);p.add_argument('out',type=Path)
    a=p.parse_args()
    for n,h in build(a.kit,a.out).items():print(h,n)
