#requires -Version 5.1
[CmdletBinding()]
param(
    [Parameter(Mandatory=$true)][ValidatePattern('^[A-Za-z0-9._:-]+$')][string]$Serial,
    [ValidatePattern('^/dev/video[0-9]{1,3}$')][string]$Device,
    [ValidateSet('192','456')][string]$Profile,
    [switch]$Discover,
    [switch]$RunReviewed,
    [string]$Adb = 'adb.exe',
    [string]$LogRoot = (Join-Path $PSScriptRoot 'VenusLogs')
)
$ErrorActionPreference='Stop'
Set-StrictMode -Version Latest
$script:AdbPath=(Get-Command $Adb -ErrorAction Stop).Source
$LogRoot=[System.IO.Path]::GetFullPath($LogRoot)
[void](New-Item -ItemType Directory -Force -Path $LogRoot)
$stamp=Get-Date -Format 'yyyyMMdd-HHmmss'
$Work=Join-Path $LogRoot ("Venus-"+$stamp+"-"+[guid]::NewGuid().ToString("N").Substring(0,8))
[void](New-Item -ItemType Directory -Path $Work)
$script:Seq=0

function Arg([string]$v){
    # All remote tokens are validated and contain no shell metacharacters.
    # Local artifact paths can contain spaces; use Windows argument quoting.
    if($v.Contains('"')){throw 'Double quote not allowed in argument'}
    return '"' + ($v -replace '(\\+)$','$1$1') + '"'
}
function Start-Adb([string[]]$AdbArgs,[string]$Name){
    $argv=@('-s',$Serial)+$AdbArgs
    $cli=($argv | ForEach-Object { Arg $_ }) -join ' '
    $stdout=Join-Path $Work "$Name.stdout.txt"; $stderr=Join-Path $Work "$Name.stderr.txt"
    $p=Start-Process -FilePath $script:AdbPath -ArgumentList $cli -NoNewWindow -PassThru -RedirectStandardOutput $stdout -RedirectStandardError $stderr
    return [pscustomobject]@{P=$p;Out=$stdout;Err=$stderr;Name=$Name}
}
function Text([string]$Path){
    if(Test-Path -LiteralPath $Path){return [string](Get-Content -LiteralPath $Path -Raw -ErrorAction SilentlyContinue)}
    return ''
}
function Stop-Local($job){
    if($null -eq $job){return}
    if(-not $job.P.HasExited){try{$job.P.Kill();[void]$job.P.WaitForExit(3000)}catch{}}
}
function Call-Adb([string[]]$AdbArgs,[string]$Name,[int]$Seconds=12){
    $script:Seq++
    $job=Start-Adb $AdbArgs ("{0:D3}-{1}" -f $script:Seq,$Name)
    $done=$job.P.WaitForExit($Seconds*1000)
    if(-not $done){Stop-Local $job}
    $code=if($done){$job.P.ExitCode}else{124}
    return [pscustomobject]@{Code=$code;Text=(Text $job.Out);Err=(Text $job.Err);Timeout=(-not $done)}
}
function Must-Adb([string[]]$AdbArgs,[string]$Name,[int]$Seconds=12){
    $r=Call-Adb $AdbArgs $Name $Seconds
    if($r.Code -ne 0){throw "$Name failed/timeout rc=$($r.Code); logs: $Work"}
    return $r.Text.Trim()
}
function Snapshot([string]$phase){
    Write-Host "Collecting $phase bounded read-only snapshots..."
    $cmds=@(
        @('bootid','cat /proc/sys/kernel/random/boot_id'),
        @('uptime','cat /proc/uptime'),
        @('enforcing','getenforce'),
        @('kernel','uname -a'),
        @('dmesg','dmesg'),
        @('video-nodes','ls -lZ /dev/video*'),
        @('interrupts','cat /proc/interrupts'),
        @('modules','cat /proc/modules'),
        @('runtime-pm','cat /sys/bus/platform/devices/aa00000.video-codec/power/runtime_status'),
        @('codec-service','dumpsys -t 8 media.codec')
    )
    foreach($item in $cmds){[void](Call-Adb @('shell',$item[1]) "$phase-$($item[0])" 12)}
}
function Same-Boot([string]$Boot){
    try{$r=Call-Adb @('shell','cat','/proc/sys/kernel/random/boot_id') 'same-boot' 8;return ($r.Code -eq 0 -and $r.Text.Trim() -eq $Boot)}catch{return $false}
}
function Exact-Probe-Pid([int]$ProbePid,[string]$Remote,[string]$Boot){
    if($ProbePid -le 1 -or -not (Same-Boot $Boot)){return $false}
    $r=Call-Adb @('shell','cat',"/proc/$ProbePid/cmdline") 'probe-cmdline' 8
    if($r.Code -ne 0){return $false}
    $parts=$r.Text.Split([char]0,[System.StringSplitOptions]::RemoveEmptyEntries)
    $expect=@("$Remote/venus_probe",'--reviewed-once',$Device,"$Remote/fixture.h264",$Boot,$Profile)
    if($parts.Length -ne $expect.Length){return $false}
    for($i=0;$i -lt $parts.Length;$i++){if($parts[$i] -cne $expect[$i]){return $false}}
    return $true
}
function Kill-Exact-Probe($job,[string]$Remote,[string]$Boot){
    $m=[regex]::Match((Text $job.Out),'(?m)PROBE_PID=([0-9]+)')
    if(-not $m.Success){return $false}
    $p=[int]$m.Groups[1].Value
    if(-not (Exact-Probe-Pid $p $Remote $Boot)){return $false}
    [void](Call-Adb @('shell','kill','-TERM',[string]$p) 'probe-term' 8)
    Start-Sleep -Seconds 2
    if(Exact-Probe-Pid $p $Remote $Boot){
        [void](Call-Adb @('shell','kill','-KILL',[string]$p) 'probe-kill' 8)
        Start-Sleep -Seconds 2
    }
    # A missing process is distinct from a disconnected or permission-denied adb.
    if(-not (Same-Boot $Boot)){return $false}
    $state=Call-Adb @('shell','cat',"/proc/$p/cmdline") 'probe-gone-check' 8
    if($state.Code -ne 0){return ($state.Err -match 'No such file|not found')}
    # An existing unrelated/reused PID is never killed; cleanup remains unverified.
    return $false
}
if($Discover -and $RunReviewed){throw 'Choose -Discover or -RunReviewed, not both.'}
if(-not $Discover -and (-not $RunReviewed -or [string]::IsNullOrEmpty($Device) -or [string]::IsNullOrEmpty($Profile))){
    throw "Read-only discovery: -Serial SERIAL -Discover. Run only after independent module review and manual load: -Serial SERIAL -Device /dev/videoN -Profile 192|456 -RunReviewed. No automatic module load."
}
Write-Host "Logs: $Work"
if((Must-Adb @('get-state') 'get-state' 8) -ne 'device'){throw 'Device is not online/authorized'}
$boot=Must-Adb @('shell','cat','/proc/sys/kernel/random/boot_id') 'boot-id' 8
if($boot -notmatch '^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$'){throw 'Invalid boot ID'}
$board=Must-Adb @('shell','getprop','ro.product.vendor.device') 'board' 8
$complete=Must-Adb @('shell','getprop','sys.boot_completed') 'boot-complete' 8
$enforce=Must-Adb @('shell','getenforce') 'enforce' 8
[void](Call-Adb @('shell','id') 'identity' 8)
$nodes=Call-Adb @('shell','for n in /sys/class/video4linux/video*; do [ -r $n/name ] && echo $n && cat $n/name; done') 'device-names' 8
Write-Host $nodes.Text
if($Discover){
    Snapshot 'discover'
    Write-Host "Read-only discovery complete. A listed node is NOT hardware decode proof."
    exit 0
}
if($board -ne 'flame' -or $complete -ne '1' -or $enforce -ne 'Enforcing'){throw 'Not stable boot-completed Enforcing Flame. Stopped without opening decoder.'}
$node=$Device.Substring(5)
$name=Must-Adb @('shell','cat',"/sys/class/video4linux/$node/name") 'decoder-name' 8
$parent=Must-Adb @('shell','readlink','-f',"/sys/class/video4linux/$node/device") 'decoder-parent' 8
if((Must-Adb @('shell','id','-u') 'require-root-user' 8) -ne '0'){throw 'Reviewed driver requires CAP_SYS_ADMIN. Use only the user-authorized existing adb root session; no automatic privilege or policy change.'}
$hfi=Must-Adb @('shell','cat','/sys/bus/platform/devices/aa00000.video-codec/flame_status') 'hfi-status' 8
if($hfi -cne ("HFI_READY_UNVERIFIED_FRAME profile="+$Profile)){throw 'Reviewed candidate HFI not ready or profile mismatch. Do not retry or load more modules.'}
if((Must-Adb @('shell','cat','/sys/module/venus_core/parameters/flame_sm8150_decode') 'decode-param' 8) -ne 'Y' -or (Must-Adb @('shell','cat','/sys/module/venus_core/parameters/flame_sm8150_qtbl') 'qtbl-param' 8) -ne $Profile -or (Must-Adb @('shell','cat','/sys/module/flame_venus_gate/parameters/enumerate') 'enum-param' 8) -ne 'Y'){throw 'Reviewed module parameter mismatch'}
if((Call-Adb @('shell','test ! -d /sys/module/venus_enc') 'no-encoder' 8).Code -ne 0){throw 'Encoder present or state unknown'}
if($name -ne 'qcom-venus-decoder' -or $parent -notmatch '/aa00000\.video-codec(?:/|$)'){throw 'Not the physical reviewed Flame Venus decoder node. No probe run.'}
# Explicit authorization by user; this script does not load, bind, unbind, reset or remove modules.
$binary=Join-Path $PSScriptRoot 'venus_probe'
$fixture=Join-Path $PSScriptRoot 'fixture.h264'
$expectBinary='7a861602da35a53039f56657da85c82a82c51e617e50b09976611445cce0a558'
$expectFixture='57663a584bd979aa91154849f93bdc441e6b9e20287bf1407c1a8f7037ffdafd'
foreach($pair in @(@($binary,$expectBinary),@($fixture,$expectFixture))){
    if((Get-FileHash -LiteralPath $pair[0] -Algorithm SHA256).Hash.ToLowerInvariant() -ne $pair[1]){throw 'Artifact SHA256 mismatch'}
}
$up=Must-Adb @('shell','cat','/proc/uptime') 'uptime-start' 8
$startSeconds=[double]::Parse(($up -split '\s+')[0],[Globalization.CultureInfo]::InvariantCulture)
$remote='/data/local/tmp/flame-venus-'+[guid]::NewGuid().ToString('N')
$hostGate=Join-Path $LogRoot ("boot-"+$boot+".attempted")
$kernelJob=$null;$codecJob=$null;$probeJob=$null
$remoteMade=$false;$probeLaunched=$false;$probeDone=$false;$safeCleanup=$false;$same=$false;$rc=124;$summary='NOT_RUN'
try{
    $kernelJob=Start-Adb @('shell','dmesg','-w') 'kernel-live'
    $codecJob=Start-Adb @('logcat','-b','main','-b','system','-v','threadtime','-s','MediaCodec','Codec2Client','CCodec','V4L2Decoder','Codec2-ComponentStore','Venus') 'codec-live'
    Snapshot 'before'
    [void](Must-Adb @('shell','mkdir',$remote) 'mkdir-probe' 8)
    $remoteMade=$true
    [void](Must-Adb @('shell','chmod','700',$remote) 'chmod-dir' 8)
    [void](Must-Adb @('push',$binary,"$remote/venus_probe") 'push-bin' 15)
    [void](Must-Adb @('push',$fixture,"$remote/fixture.h264") 'push-fixture' 15)
    [void](Must-Adb @('shell','chmod','700',"$remote/venus_probe") 'chmod-bin' 8)
    [void](Must-Adb @('shell','chmod','400',"$remote/fixture.h264") 'chmod-fixture' 8)
    $b=Must-Adb @('shell','sha256sum',"$remote/venus_probe") 'device-bin-hash' 8
    $f=Must-Adb @('shell','sha256sum',"$remote/fixture.h264") 'device-fixture-hash' 8
    if(($b -split '\s+')[0] -cne $expectBinary -or ($f -split '\s+')[0] -cne $expectFixture){throw 'Remote artifact SHA mismatch'}
    if(-not (Same-Boot $boot)){throw 'Boot changed before launch'}
    # Atomically commit a host-side gate. The ARM64 tool also keeps an independent
    # per-boot exclusive marker before actual hardware open.
    try{$guard=[System.IO.File]::Open($hostGate,[System.IO.FileMode]::CreateNew,[System.IO.FileAccess]::Write,[System.IO.FileShare]::None)}
    catch{throw "Hardware attempt already recorded for this boot: $hostGate. Do not delete to retry; reboot deliberately after review."}
    try{$w=[IO.StreamWriter]::new($guard);$w.WriteLine("$Serial $Device $stamp");$w.Flush();$w.Dispose()}finally{$guard.Dispose()}
    $probeJob=Start-Adb @('shell',"$remote/venus_probe",'--reviewed-once',$Device,"$remote/fixture.h264",$boot,$Profile) 'probe'
    $probeLaunched=$true
    Write-Host 'One hardware decode attempt running (bounded). Do not disconnect.'
    $probeDone=$probeJob.P.WaitForExit(65000)
    if($probeDone){$rc=$probeJob.P.ExitCode;$safeCleanup=($rc -eq 0 -or (Text $probeJob.Out) -match 'RESULT status=\S+.*cleaned=1')}
    else{
        Write-Warning 'Host watchdog: probe did not exit in 65 seconds.'
        Stop-Local $probeJob
        $safeCleanup=Kill-Exact-Probe $probeJob $remote $boot
        $rc=124
    }
    $same=Same-Boot $boot
    if($same){Start-Sleep -Seconds 2;Snapshot 'after'}
    $out=Text $probeJob.Out
    $matches=[regex]::Matches($out,'(?m)RESULT status=([^\s]+) code=(\d+) stage=(\S+) submitted=(\d+) consumed=(\d+) frames=(\d+) matched=(\d+) ts_matches=(\d+) source=(\d+) stop=(\d+) last=(\d+) eos=(\d+) cleaned=(\d+)')
    $strict=$false
    if($matches.Count -eq 1){
        $g=$matches[0].Groups
        $summary=$g[1].Value
        $strict=($rc -eq 0 -and $g[1].Value -eq 'PASS_HW_DECODE' -and $g[2].Value -eq '0' -and $g[4].Value -eq '24' -and $g[5].Value -eq '24' -and $g[6].Value -eq '24' -and $g[7].Value -eq '24' -and $g[8].Value -eq '24' -and $g[9].Value -eq '1' -and $g[10].Value -eq '1' -and $g[11].Value -eq '1' -and $g[12].Value -eq '1' -and $g[13].Value -eq '1')
    }elseif($rc -eq 124){$summary='TIMEOUT_OR_TRANSPORT_LOST'}else{$summary='INCOMPLETE_RESULT'}
    $afterEnforce=if($same){(Call-Adb @('shell','getenforce') 'enforce-after' 8).Text.Trim()}else{''}
    # Only consider new kernel messages after the monotonic pre-test point.
    $alerts=@()
    $kernelText=''
    if($null -ne $kernelJob){$kernelText=Text $kernelJob.Out}
    foreach($file in (Get-ChildItem -LiteralPath $Work -Filter '*-after-dmesg.stdout.txt')){$kernelText += "`n" + (Text $file.FullName)}
    $kernelObserved=($kernelText -match '\[\s*\d+\.\d+\]')
    if($kernelObserved){
        foreach($line in ($kernelText -split '\r?\n')){
            $m=[regex]::Match($line,'\[\s*(\d+\.\d+)\]')
            if($m.Success -and [double]::Parse($m.Groups[1].Value,[Globalization.CultureInfo]::InvariantCulture) -ge $startSeconds -and $line -match '(?i)kernel panic|watchdog.{0,80}(bite|fatal)|arm-smmu.{0,80}fault|iommu.{0,80}fault|venus.{0,120}(fatal|sys.?error|session.?error|timed? ?out|failed)|video-codec.{0,120}(fatal|error|timeout|failed)|avc:.{0,200}(venus|video[0-9]+|video_device|video-codec)'){$alerts+=$line}
        }
    }
    $alerts | Set-Content -LiteralPath (Join-Path $Work 'kernel-alerts.txt')
    if($strict -and $same -and $afterEnforce -eq 'Enforcing' -and $alerts.Count -eq 0 -and $kernelObserved){$summary='PASS_HW_DECODE'}
    elseif($strict){$summary='CONTENT_PROOF_BUT_BOOT_OR_KERNEL_GATE_FAILED';$rc=10}
    if(-not $same){$summary='BOOT_CHANGED_OR_DEVICE_LOST';$rc=11}
    $report=[ordered]@{status=$summary;probe_exit=$rc;same_boot=$same;enforcing_after=$afterEnforce;kernel_log_observed=$kernelObserved;new_kernel_alerts=$alerts.Count;probe_completed=$probeDone;cleanup_allowed=$safeCleanup;node=$Device;profile=$Profile;boot_id=$boot;fixture_sha256=$expectFixture;elf_sha256=$expectBinary}
    $report|ConvertTo-Json | Set-Content -LiteralPath (Join-Path $Work 'result.json') -Encoding UTF8
    Write-Host ($report|ConvertTo-Json)
} catch {
    $_ | Out-String | Set-Content -LiteralPath (Join-Path $Work 'host-error.txt')
    Write-Error -ErrorAction Continue $_
    if($probeLaunched -and -not $probeDone){Stop-Local $probeJob;$safeCleanup=Kill-Exact-Probe $probeJob $remote $boot}
    if($rc -eq 0){$rc=12}
} finally {
    if($remoteMade -and (-not $probeLaunched -or $safeCleanup) -and (Same-Boot $boot)){
        [void](Call-Adb @('shell','rm','-f',"$remote/venus_probe","$remote/fixture.h264") 'cleanup-probe-files' 8)
        [void](Call-Adb @('shell','rmdir',$remote) 'cleanup-probe-dir' 8)
    }elseif($remoteMade){Write-Warning "Remote test directory retained: $remote; device state/cleanup unverified. No automatic reboot or module removal."}
    Stop-Local $kernelJob
    Stop-Local $codecJob
    Stop-Local $probeJob
    Write-Host "Logs retained in $Work. Per-boot markers intentionally retained."
}
exit $rc
