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
if (-not ('FlameR9HostFix.Job' -as [type])) {
 Add-Type -TypeDefinition @'
using System;
using System.Diagnostics;
using System.IO;
using System.Text;
using System.Threading;
using System.Threading.Tasks;

namespace FlameR9HostFix {
    // Only host-owned child process and host log files. No device-side actions.
    public sealed class Result {
        public int Code;
        public int ActualExitCode = -1;
        public bool TimedOut;
        public bool Exited;
        public bool NaturalExit;
        public bool DrainComplete;
    }
    public sealed class Job {
        readonly Process proc;
        readonly FileStream stdout, stderr;
        readonly Stream procOut, procErr;
        readonly Task<bool> outPump, errPump;
        Result cached;
        static bool Pump(Stream src, FileStream dst) {
            try {
                byte[] b = new byte[16384];
                int n;
                while ((n = src.Read(b, 0, b.Length)) != 0) {
                    dst.Write(b, 0, n);
                    dst.Flush(); // Share complete live chunks with Get-Content / a reader.
                }
                dst.Flush();
                return true;
            } catch (Exception) {
                return false;
            } finally {
                try { dst.Dispose(); } catch {}
            }
        }
        static Task<bool> StartPump(Stream src, FileStream dst) {
            // Concurrent independent pumps. Never wait on the process before
            // both pipes are draining; avoid PowerShell event-runspace callbacks.
            return Task.Factory.StartNew(() => Pump(src, dst),
                CancellationToken.None, TaskCreationOptions.LongRunning, TaskScheduler.Default);
        }
        public Job(string exe, string args, string outPath, string errPath) {
            FileStream o = null, e = null;
            Process p = null;
            try {
                o = new FileStream(outPath, FileMode.CreateNew, FileAccess.Write, FileShare.Read);
                e = new FileStream(errPath, FileMode.CreateNew, FileAccess.Write, FileShare.Read);
                p = new Process();
                p.StartInfo = new ProcessStartInfo(exe, args);
                p.StartInfo.UseShellExecute = false;
                p.StartInfo.CreateNoWindow = true;
                p.StartInfo.RedirectStandardOutput = true;
                p.StartInfo.RedirectStandardError = true;
                p.StartInfo.RedirectStandardInput = true;
                p.StartInfo.EnvironmentVariables.Remove("ANDROID_SERIAL");
                if (!p.Start()) throw new IOException("Host child process did not start");
                p.StandardInput.Close();
                proc = p;
                stdout = o; stderr = e;
                procOut = p.StandardOutput.BaseStream; procErr = p.StandardError.BaseStream;
                outPump = StartPump(procOut, stdout); errPump = StartPump(procErr, stderr);
            } catch {
                if (p != null) {
                    try { if (!p.HasExited) p.Kill(); } catch {}
                    try { p.Dispose(); } catch {}
                }
                if (o != null) o.Dispose();
                if (e != null) e.Dispose();
                throw;
            }
        }
        public bool Alive {
            get {
                if (cached != null) return false;
                try {
                    // Clean stderr EOF may happen before stdout; stdout EOF or a
                    // failing stderr pump is never a trustworthy live collector.
                    return !proc.HasExited && !outPump.IsCompleted &&
                        !(errPump.IsCompleted && (errPump.Status != TaskStatus.RanToCompletion || !errPump.Result));
                } catch { return false; }
            }
        }
        public Result End(int ms, bool stop) {
            if (cached != null) return cached;
            Result r = new Result();
            bool done = false, exitValid = false;
            try { done = proc.WaitForExit(stop ? 0 : ms); } catch {}
            r.NaturalExit = done;
            r.TimedOut = !stop && !done;
            if (!done) {
                try { if (!proc.HasExited) proc.Kill(); } catch {}
                try { done = proc.WaitForExit(3000); } catch {}
            }
            r.Exited = done;
            if (done) {
                // This retained Process owns the original OS process handle.
                // Never guess success from host stdout or a nullable PS property.
                try { r.ActualExitCode = proc.ExitCode; exitValid = true; } catch {}
            }
            try {
                bool both = Task.WaitAll(new Task[] { outPump, errPump }, 4000);
                r.DrainComplete = both && outPump.Result && errPump.Result;
            } catch { r.DrainComplete = false; }
            if (!r.DrainComplete) {
                // Inherited pipe handles can prevent EOF. Bound the wait,
                // retain partial evidence, close only our streams and fail closed.
                try { procOut.Dispose(); } catch {}
                try { procErr.Dispose(); } catch {}
                try { Task.WaitAll(new Task[] { outPump, errPump }, 1000); } catch {}
                try { stdout.Dispose(); } catch {}
                try { stderr.Dispose(); } catch {}
            }
            try { proc.Dispose(); } catch {}
            r.Code = r.TimedOut ? 124 : (!r.DrainComplete || !r.Exited || !exitValid ? 125 :
                     (stop && !r.NaturalExit ? 124 : r.ActualExitCode));
            cached = r;
            return r;
        }
        public static string ReadText(string path) {
            if (!File.Exists(path)) return String.Empty;
            // The writer may still be pumping. Sharing is symmetric on Windows:
            // this reader must permit the writer's existing write access.
            using (FileStream f = new FileStream(path, FileMode.Open, FileAccess.Read, FileShare.ReadWrite | FileShare.Delete))
            using (StreamReader s = new StreamReader(f, new UTF8Encoding(false, false), true)) {
                return s.ReadToEnd();
            }
        }
    }
}
'@ -Language CSharp
}
function Start-Adb([string[]]$AdbArgs,[string]$Name){
    $argv=@('-s',$Serial)+$AdbArgs
    $cli=($argv | ForEach-Object { Arg $_ }) -join ' '
    $stdout=Join-Path $Work "$Name.stdout.txt"; $stderr=Join-Path $Work "$Name.stderr.txt"
    $hostJob=[FlameR9HostFix.Job]::new($script:AdbPath,$cli,$stdout,$stderr)
    return [pscustomobject]@{Host=$hostJob;Out=$stdout;Err=$stderr;Name=$Name}
}
function Text([string]$Path){return [FlameR9HostFix.Job]::ReadText($Path)}
function Stop-Local($job){if($null -ne $job){try{[void]$job.Host.End(0,$true)}catch{}}}
function Call-Adb([string[]]$AdbArgs,[string]$Name,[int]$Seconds=12){
    $script:Seq++
    $job=Start-Adb $AdbArgs ("{0:D3}-{1}" -f $script:Seq,$Name)
    try{
        $r=$job.Host.End($Seconds*1000,$false)
        return [pscustomobject]@{Code=[int]$r.Code;Text=(Text $job.Out);Err=(Text $job.Err);Timeout=$r.TimedOut;DrainComplete=$r.DrainComplete;ActualExitCode=$r.ActualExitCode}
    }finally{Stop-Local $job}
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
# R11: printk timestamps are not /proc/uptime (which can include suspend).
function Get-PrintkLast([string]$Text){
    $last=-1.0
    foreach($t in [regex]::Matches($Text,'(?m)^\s*(?:<\d+>)?\[\s*(\d+\.\d+)\]')){
        $v=[double]::Parse($t.Groups[1].Value,[Globalization.CultureInfo]::InvariantCulture)
        if($v -gt $last){$last=$v}
    }
    return $last
}
function Get-KernelReleaseProof([string]$Text,[double]$Start){
    $observed=$false;$alerts=@();$ends=@()
    $serious='(?i)kernel panic|watchdog.{0,80}(bite|fatal)|remoteproc.{0,100}(?:crash(?:ed| detected)|fatal|recover(?:ing|ed|y started)|subsystem restart)|(?:slpi|sdsp|5c00000\.remoteproc).{0,100}(?:crash(?:ed| detected)|fatal|forcing SLPI SSR|recover(?:ing|ed|y started))|arm-smmu.{0,80}fault|iommu.{0,80}fault|flame-venus-gate:.{0,80}GFAIL_STOP|venus.{0,120}(fatal|sys.?error|session.?error|timed? ?out|timeout|FAILED_(QUARANTINED|STOPPED)|PAS.{0,40}fail|firmware.{0,40}fail|HFI.{0,40}fail)|video-codec.{0,120}(fatal|session.?error|sys.?error|timeout|failed)|avc:.{0,200}denied.{0,200}(venus|video[0-9]+|video_device|video-codec)'
    # No exemption for an actual ABORT/PAS/quarantine or old nonzero release
    # status. A successful PAS stop is NOT normal session END teardown.
    $releaseError='^qcom-venus aa00000\.video-codec: SM8150 (?:decoder release (?:failed\b|status=(?:-[0-9]+|[1-9][0-9]*)(?:\s|$)|outcome=(?!END status=0$).*)|HFI session wait failed\b|actual PAS stop ret=|PAS stop failed\b|retaining [0-9]+ MMAP buffers\b|source event invalid\b|unsupported sequence property\b|malformed sequence event\b|unknown actual source event\b|unexpected second source event\b)'
    $endPattern='^qcom-venus aa00000\.video-codec: SM8150 decoder release outcome=END status=0$'
    foreach($line in ($Text -split '\r?\n')){
        $m=[regex]::Match($line,'^\s*(?:<\d+>)?\[\s*(\d+\.\d+)\]\s+(.*)$')
        if(!$m.Success){continue}
        $stamp=[double]::Parse($m.Groups[1].Value,[Globalization.CultureInfo]::InvariantCulture)
        if($stamp -lt $Start){continue}
        $observed=$true;$msg=$m.Groups[2].Value
        # Snapshot and live logs can contain the same actual record, so count
        # distinct full timestamped rows, never two copies of one event.
        if($msg -cmatch $endPattern -and $ends -cnotcontains $line){$ends+=@($line)}
        if(($msg -cmatch $releaseError -or $line -match $serious) -and $alerts -cnotcontains $line){$alerts+=@($line)}
    }
    return [pscustomobject]@{Observed=$observed;EndRows=@($ends);EndCount=$ends.Count;Alerts=@($alerts);AlertCount=$alerts.Count}
}
function Get-NativeResult([string]$Text){
    $rows=[regex]::Matches($Text,'(?m)^T\+[0-9]+ms RESULT status=([^\s]+) code=(\d+) stage=(\S+) submitted=(\d+) consumed=(\d+) frames=(\d+) matched=(\d+) ts_matches=(\d+) source=(\d+) stop=(\d+) last=(\d+) eos=(\d+) cleaned=(\d+)\r?$')
    if($rows.Count -ne 1){return $null}
    $g=$rows[0].Groups
    return [pscustomobject]@{status=$g[1].Value;code=[int]$g[2].Value;stage=$g[3].Value;submitted=[int]$g[4].Value;consumed=[int]$g[5].Value;frames=[int]$g[6].Value;matched=[int]$g[7].Value;ts_matches=[int]$g[8].Value;source=[int]$g[9].Value;stop=[int]$g[10].Value;last=[int]$g[11].Value;eos=[int]$g[12].Value;cleaned=[int]$g[13].Value}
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
$expectBinary='246c2208a0c1f9a999a7b4ba5ebd7fbcf7b17ccb3e90243ccc9729405f3c2e1e'
$expectFixture='57663a584bd979aa91154849f93bdc441e6b9e20287bf1407c1a8f7037ffdafd'
foreach($pair in @(@($binary,$expectBinary),@($fixture,$expectFixture))){
    if((Get-FileHash -LiteralPath $pair[0] -Algorithm SHA256).Hash.ToLowerInvariant() -ne $pair[1]){throw 'Artifact SHA256 mismatch'}
}
# Anchor current native phase to the actual printk clock before staging/open.
$prePrintk=Must-Adb @('shell','dmesg') 'native-printk-anchor' 10
$startSeconds=Get-PrintkLast $prePrintk
if($startSeconds -lt 0){throw 'Cannot establish actual pre-native printk timestamp; STOP before open.'}
$remote='/data/local/tmp/flame-venus-'+[guid]::NewGuid().ToString('N')
$hostGate=Join-Path $LogRoot ("boot-"+$boot+".attempted")
$kernelJob=$null;$codecJob=$null;$probeJob=$null
$remoteMade=$false;$probeLaunched=$false;$probeDone=$false;$safeCleanup=$false;$same=$false;$rc=124;$summary='NOT_RUN'
$native=$null;$afterEnforce='';$afterHfi='';$kernelDrain=$false;$proof=$null;$releaseVerified=$false
try{
    $kernelJob=Start-Adb @('shell','dmesg -w | head -n 50000') 'kernel-live'
    $codecJob=Start-Adb @('logcat','-b','main','-b','system','-v','threadtime','-s','MediaCodec','Codec2Client','CCodec','V4L2Decoder','Codec2-ComponentStore','Venus') 'codec-live'
    Snapshot 'before'
    if(!$kernelJob.Host.Alive -or !(Test-Path -LiteralPath $kernelJob.Out -PathType Leaf) -or (Get-Item -LiteralPath $kernelJob.Out).Length -eq 0){throw 'Native live kernel collector not active; STOP before open.'}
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
    $pr=$probeJob.Host.End(65000,$false)
    $rc=[int]$pr.Code
    $probeDone=($pr.NaturalExit -and $pr.Exited -and $pr.DrainComplete)
    if($probeDone){$safeCleanup=($rc -eq 0 -or (Text $probeJob.Out) -match 'RESULT status=\S+.*cleaned=1')}
    else{
        Write-Warning "Host probe exit/drain unverified: rc=$rc actual=$($pr.ActualExitCode) drained=$($pr.DrainComplete)."
        Stop-Local $probeJob
        $safeCleanup=Kill-Exact-Probe $probeJob $remote $boot
        if($rc -eq 0){$rc=125}
    }
    $same=Same-Boot $boot
    if($same){Start-Sleep -Seconds 2;Snapshot 'after'}
    $out=Text $probeJob.Out
    $native=Get-NativeResult $out
    $strict=$false
    if($null -ne $native){
        $summary=$native.status
        $strict=($rc -eq 0 -and $native.status -ceq 'PASS_HW_DECODE' -and $native.code -eq 0 -and $native.stage -ceq 'complete' -and $native.submitted -eq 24 -and $native.consumed -eq 24 -and $native.frames -eq 24 -and $native.matched -eq 24 -and $native.ts_matches -eq 24 -and $native.source -eq 1 -and $native.stop -eq 1 -and $native.last -eq 1 -and $native.eos -eq 1 -and $native.cleaned -eq 1)
    }elseif($rc -eq 124){$summary='TIMEOUT_OR_TRANSPORT_LOST'}else{$summary='INCOMPLETE_RESULT'}
    if($same){
        $q=Call-Adb @('shell','getenforce') 'enforce-after' 8
        if($q.Code -eq 0){$afterEnforce=$q.Text.Trim()}
        $q=Call-Adb @('shell','cat','/sys/bus/platform/devices/aa00000.video-codec/flame_status') 'hfi-after-release' 8
        if($q.Code -eq 0){$afterHfi=$q.Text.Trim()}
    }
    # Independently establish firmware END and no serious alert in this exact
    # native session; a zero close/STREAMOFF alone was not sufficient on R10.
    $kernelText='';$kernelDrain=$false
    if($null -ne $kernelJob){
        $kernelWasLive=$kernelJob.Host.Alive
        $ke=$kernelJob.Host.End(0,$true)
        $kernelDrain=($kernelWasLive -and $ke.DrainComplete -and $ke.Exited)
        $kernelText=Text $kernelJob.Out
    }
    $kernelCapOK=(@($kernelText -split '\r?\n').Count -lt 50000)
    foreach($file in (Get-ChildItem -LiteralPath $Work -Filter '*-after-dmesg.stdout.txt')){$kernelText += "`n" + (Text $file.FullName)}
    $proof=Get-KernelReleaseProof $kernelText $startSeconds
    $proof.Alerts | Set-Content -LiteralPath (Join-Path $Work 'kernel-alerts.txt')
    $proof.EndRows | Set-Content -LiteralPath (Join-Path $Work 'actual-firmware-end.txt')
    $releaseVerified=($proof.Observed -and $proof.EndCount -eq 1 -and $proof.AlertCount -eq 0 -and $kernelDrain -and $kernelCapOK -and $same -and $afterEnforce -ceq 'Enforcing' -and $afterHfi -ceq ('HFI_READY_UNVERIFIED_FRAME profile='+$Profile))
    if($strict -and $releaseVerified){$summary='PASS_HW_DECODE'}
    elseif($strict){$summary='CONTENT_PROOF_BUT_BOOT_OR_KERNEL_GATE_FAILED';$rc=10}
    if(!$strict -and $rc -eq 0){$summary='INCOMPLETE_RESULT';$rc=12}
    if(-not $same){$summary='BOOT_CHANGED_OR_DEVICE_LOST';$rc=11}
    $report=[ordered]@{status=$summary;probe_exit=$rc;native_result=$native;native_stdout='probe.stdout.txt';same_boot=$same;enforcing_after=$afterEnforce;hfi_after_release=$afterHfi;printk_anchor=$startSeconds;kernel_log_observed=$proof.Observed;kernel_log_drained=$kernelDrain;kernel_log_cap_ok=$kernelCapOK;new_kernel_alerts=$proof.AlertCount;actual_firmware_end_count=$proof.EndCount;firmware_release_verified=$releaseVerified;probe_completed=$probeDone;cleanup_allowed=$safeCleanup;node=$Device;profile=$Profile;boot_id=$boot;fixture_sha256=$expectFixture;elf_sha256=$expectBinary}
    $report|ConvertTo-Json -Depth 5 | Set-Content -LiteralPath (Join-Path $Work 'result.json') -Encoding UTF8
    Write-Host ($report|ConvertTo-Json -Depth 5)
} catch {
    $_ | Out-String | Set-Content -LiteralPath (Join-Path $Work 'host-error.txt')
    Write-Error -ErrorAction Continue $_
    if($probeLaunched -and -not $probeDone){Stop-Local $probeJob;$safeCleanup=Kill-Exact-Probe $probeJob $remote $boot}
    if($rc -eq 0){$rc=12}
} finally {
    if($remoteMade -and (-not $probeLaunched -or $safeCleanup) -and (Same-Boot $boot)){
        try {
            $rm=Call-Adb @('shell','rm','-f',"$remote/venus_probe","$remote/fixture.h264") 'cleanup-probe-files' 8
            $rd=Call-Adb @('shell','rmdir',$remote) 'cleanup-probe-dir' 8
            if($rm.Code -ne 0 -or $rd.Code -ne 0){throw "Remote cleanup rc=$($rm.Code),$($rd.Code)"}
        } catch {
            Write-Warning "Remote cleanup unverified: $_"
            if($rc -eq 0){$rc=13;$summary='REMOTE_CLEANUP_UNVERIFIED'}
        }
    }elseif($remoteMade){
        Write-Warning "Remote test directory retained: $remote; device state/cleanup unverified. No automatic reboot or module removal."
        if($rc -eq 0){$rc=13;$summary='REMOTE_CLEANUP_UNVERIFIED'}
    }
    Stop-Local $kernelJob
    Stop-Local $codecJob
    Stop-Local $probeJob
    if(!(Test-Path -LiteralPath (Join-Path $Work 'result.json'))){
        # Preserve exact native counters/PTS from the original process output,
        # even if host-side evidence collection failed after the hardware run.
        if($null -eq $native -and $null -ne $probeJob){try{$native=Get-NativeResult (Text $probeJob.Out)}catch{}}
        [ordered]@{status='HOST_OR_TRANSPORT_FAIL';probe_exit=$rc;native_result=$native;native_stdout='probe.stdout.txt';same_boot=$same;enforcing_after=$afterEnforce;hfi_after_release=$afterHfi;firmware_release_verified=$false;probe_completed=$probeDone;cleanup_allowed=$safeCleanup;node=$Device;profile=$Profile;boot_id=$boot;fixture_sha256=$expectFixture;elf_sha256=$expectBinary}|ConvertTo-Json -Depth 5|Set-Content -LiteralPath (Join-Path $Work 'result.json') -Encoding UTF8
    }
    if($rc -eq 13 -and (Test-Path -LiteralPath (Join-Path $Work 'result.json'))){
        $prior=Get-Content -LiteralPath (Join-Path $Work 'result.json') -Raw|ConvertFrom-Json
        $prior.status=$summary;$prior.probe_exit=$rc;$prior.cleanup_allowed=$false
        $prior|ConvertTo-Json -Depth 5|Set-Content -LiteralPath (Join-Path $Work 'result.json') -Encoding UTF8
    }
    Write-Host "Logs retained in $Work. Per-boot markers intentionally retained."
}
exit $rc
