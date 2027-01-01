#requires -Version 5.1
# R15 actual awake, public Android Codec2 qualification. No sleep/PM or broad codec claim.
# Historical soft restart may already have occurred; current desktop and DSPs must be stable.
# No flash/fastboot, reboot, reset, unbind or retry. Explicit single public qualification only.
[CmdletBinding()]
param(
 [Parameter(Mandatory=$true)][ValidatePattern('^[A-Za-z0-9][A-Za-z0-9_.:-]*$')][string]$Serial,
 [ValidateSet('Awake')][string]$Mode='Awake',
 [Parameter(Mandatory=$true)][switch]$Reviewed,
 [switch]$ProcessedCamera,
 [switch]$Airbrush,
 [switch]$GNSS
)
$ErrorActionPreference='Stop'
$root=$PSScriptRoot
$logRoot=Join-Path $root 'VenusLogs';[void](New-Item -ItemType Directory -Force -Path $logRoot)
$run=Join-Path $logRoot ('R15-Joint-'+$Mode+'-'+(Get-Date -Format 'yyyyMMdd-HHmmss')+'-'+[guid]::NewGuid().ToString('N').Substring(0,6))
[void](New-Item -ItemType Directory -Path $run)
function Write-EvidenceZip {
 try{
  $zip=$run+'.zip'
  if(Test-Path -LiteralPath $zip){throw 'Evidence ZIP already exists'}
  Compress-Archive -LiteralPath $run -DestinationPath $zip -CompressionLevel Optimal -ErrorAction Stop
  Write-Host "Upload this evidence ZIP: $zip"
 }catch{Write-Warning ("Local evidence ZIP unavailable; folder retained: "+$run+" "+$_.Exception.Message)}
}
try{
 if(!$Reviewed){throw 'Explicit -Reviewed required; this enables one native gate/core/decoder test.'}
 if($ProcessedCamera -and $Mode -cne 'Awake'){throw 'ProcessedCamera is optional only in Awake mode.'}
 # Root final integrator must replace both placeholders. No unreviewed locks.
 $commonPin='__COMMON_SHA__'
 $candidatePin='__CANDIDATE_SHA__'
 if($commonPin -cnotmatch '^[0-9a-f]{64}$' -or $candidatePin -cnotmatch '^[0-9a-f]{64}$'){throw 'UNFINALIZED R13 source template. STOP before any ADB operation.'}
 $common=Join-Path $PSScriptRoot 'Common.ps1'
 if((Get-FileHash -LiteralPath $common -Algorithm SHA256).Hash.ToLowerInvariant() -cne $commonPin){throw 'Wrong R13 kit Common.ps1; STOP.'}
 . $common
 $release=Get-ReleaseLock
 if($release.kernel_release -cne '6.18.39-4k-g3dd93d5f1d92-dirty-f25-r15-joint'){throw 'Wrong release version; STOP.'}
 $root=$script:PackageRoot
 $adb=Join-Path (Split-Path -Parent $root) 'adb.exe'
 if(!(Test-Path -LiteralPath $adb -PathType Leaf)){throw 'Place Flame-R13 inside original platform-tools (adb.exe one level above).'}
 Remove-Item Env:ANDROID_SERIAL -ErrorAction SilentlyContinue
}catch{
 [ordered]@{status='STOP';scope=$Mode;stage='local-preflight';reason=$_.Exception.Message;native_status='NOT_TESTED';sensor_stability='NOT_TESTED';sensor_sleep='NOT_TESTED';camera_status='NOT_TESTED';local_codec2='NOT_TESTED';android_codec2='OFF_UNPROVEN'}|ConvertTo-Json|Set-Content -LiteralPath (Join-Path $run 'summary.json') -Encoding UTF8
 Write-Warning ("STOP local preflight: "+$_.Exception.Message)
 Write-EvidenceZip
 exit 1
}
$script:seqNum=0;$live=$null;$guards=@();$boot='';$systemPid='';$slot='';$remote='';$attempted=$false;$finished=$false;$stage='preflight';$systemStart=-1;$canPreserve=$false;$coreStart=-1.0;$fallbackExempt=@();$coreProofVerified=$false;$sg=$null;$sgDone=$false;$motionCode=-1;$sensorStatus='NOT_TESTED';$cameraStatus='NOT_TESTED';$nativeStatus='NOT_TESTED';$nativeExit=-1;$nativeResultStatus='MISSING';$nativeStart=-1.0;$lastKernelText='';$nativeEndCount=0;$publicState=$null;$publicResult=$null;$publicStatus='NOT_TESTED';$publicEndCount=0;$airbrushStatus='NOT_TESTED';$gnssStatus='NOT_TESTED';$publicOptin=$false;$stageRemote='';$stageState='NOT_CREATED';$hostMarkerState='NOT_COMMITTED';$gateDispatchState='NOT_REQUESTED';$localC2Status='NOT_TESTED';$localC2Exit=-1;$localC2EndCount=0;$sleepStatus='NOT_TESTED';$sleepCycles=0;$pmBaseline=$null
function Need([bool]$Ok,[string]$Why){if(!$Ok){throw $Why}}
function Step([string]$Text){Write-Host $Text;Add-Content -LiteralPath (Join-Path $run 'steps.txt') -Value ("$(Get-Date -Format o) $Text") -Encoding UTF8}
try{
if (-not ('FlameR13JointHost.Job' -as [type])) {
 Add-Type -TypeDefinition @'
using System;
using System.Diagnostics;
using System.IO;
using System.Text;
using System.Threading;
using System.Threading.Tasks;

namespace FlameR13JointHost {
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
}catch{
 [ordered]@{status='STOP';scope=$Mode;stage='host-compiler-preflight';reason=$_.Exception.Message;native_status='NOT_TESTED';sensor_stability='NOT_TESTED';sensor_sleep='NOT_TESTED';camera_status='NOT_TESTED';local_codec2='NOT_TESTED';android_codec2='OFF_UNPROVEN'}|ConvertTo-Json|Set-Content -LiteralPath (Join-Path $run 'summary.json') -Encoding UTF8
 Write-Warning ("STOP host compiler: "+$_.Exception.Message)
 Write-EvidenceZip
 exit 1
}
function Start-HostAdb([string[]]$Argv,[string]$Name){
 $script:seqNum++
 $tag=Join-Path $run ('{0:D3}-{1}' -f $script:seqNum,$Name)
 $args2=(@('-s',$Serial)+$Argv|ForEach-Object {Quote-ProcessArg $_}) -join ' '
 $hostJob=[FlameR13JointHost.Job]::new($adb,$args2,"$tag.out","$tag.err")
 return [pscustomobject]@{Host=$hostJob;Out="$tag.out";Err="$tag.err"}
}
function Stop-Host($J){if($null -ne $J){try{[void]$J.Host.End(0,$true)}catch{}}}
function A([string[]]$Argv,[string]$Name,[int]$Seconds=8,[switch]$Optional){
 $j=Start-HostAdb $Argv $Name
 try{
  $r=$j.Host.End($Seconds*1000,$false)
  [int]$code=$r.Code
  $txt=[FlameR13JointHost.Job]::ReadText($j.Out)
  if(!$Optional -and $code -ne 0){throw "$Name rc=$code actual=$($r.ActualExitCode) drained=$($r.DrainComplete); STOP, no retry. $run"}
  return [pscustomobject]@{Code=$code;Text=$txt.Trim();DrainComplete=$r.DrainComplete}
 }finally{Stop-Host $j}
}
function S([string]$Command,[string]$Name,[int]$Seconds=8){return (A @('shell',$Command) $Name $Seconds).Text}
function Check-Hash([string]$Remote,[string]$SHA){
 $row=(S "sha256sum $Remote" 'remote-sha') -split '\s+'
 Need ($row.Count -ge 2 -and $row[0] -ceq $SHA) "Remote SHA mismatch: $Remote"
}
function Current-SystemStart {
 Need ($systemPid -cmatch '^[1-9][0-9]{0,9}$') 'Invalid system_server PID'
 $row=S "cat /proc/$systemPid/stat" 'system-server-startticks'
 $a=$row.IndexOf('(');$b=$row.LastIndexOf(')')
 Need ($a -gt 0 -and $b -gt $a -and $row.Substring(0,$a).Trim() -ceq $systemPid) 'system_server stat identity mismatch'
 $f=@($row.Substring($b+1).Trim() -split '\s+')
 Need ($f.Count -ge 20 -and $f[0] -cmatch '^[A-Za-z]$' -and @('Z','X','x') -cnotcontains $f[0] -and $f[19] -match '^[1-9][0-9]{0,18}$') 'system_server process state/starttime unproven'
 return [long]$f[19]
}
function Base-Identity{
 Need ((S 'cat /proc/sys/kernel/random/boot_id' 'boot-id') -ceq $boot) 'Boot changed / adb lost'
 Need ((S 'uname -r' 'kernel') -ceq $release.kernel_release) 'Wrong running R13 kernel'
 Need ((S 'getenforce' 'enforcing') -ceq 'Enforcing') 'SELinux not Enforcing'
 Need ((S 'getprop sys.boot_completed' 'boot-completed') -ceq '1') 'Android desktop not ready'
 Need ((S 'pidof system_server' 'system-server-pid') -ceq $systemPid) 'system_server restarted or absent'
 Need ((S 'getprop ro.boot.slot_suffix' 'slot') -ceq $slot) 'Unexpected active slot change'
}
function Same-Boot {
 Base-Identity
 Need ((S 'id -u' 'current-existing-root') -ceq '0') 'Existing adb root session required; no adbd restart performed'
 Need ((Current-SystemStart) -eq $systemStart) 'system_server starttime changed'
}
function Healthy {
 Same-Boot
 Need ((S 'getprop ro.product.vendor.device' 'board') -ceq 'flame') 'Wrong board'
 if($Mode -ceq 'Awake'){
  foreach($k in @('registry_ready','listener_registered','ssc_ready')){Need ((S "getprop vendor.flame.sensor.$k" "ssc-$k") -ceq '1') "SSC $k not ready"}
  Need ((S 'getprop vendor.flame.sensor.first_hal_started' 'ssc-first-hal-started') -ceq '1') 'Sensor HAL startup unverified'
  Need ((S 'getprop vendor.flame.sensor.recovery_attempted' 'ssc-recovery-attempted') -ceq '0') 'SSC recovery occurred in joint qualification'
  Need ((S 'getprop vendor.flame.sensor.suid_observed' 'ssc-real-suid') -ceq 'ready:r=ok,a=ok,g=ok') 'Real SSC SUID gate absent'
 }
 # Joint mode is the only reviewed R13 entry.
 $rp=@((S 'for n in /sys/class/remoteproc/remoteproc*; do [ -r $n/name ] && [ -r $n/state ] && echo $(cat $n/name):$(cat $n/state); done' 'four-remoteprocs') -split '\r?\n'|Where-Object{$_})
 Need ($rp.Count -eq 4 -and (($rp|Sort-Object)-join ',') -ceq 'adsp:running,cdsp:running,modem:running,slpi:running') 'Exactly ADSP/CDSP/modem/SLPI running required'
 if($null -ne $script:pmBaseline){Need-Awake ('healthy-'+$stage)}
}
function No-Early {
 Need ((S "tr -d '\000' < /proc/device-tree/soc@0/video-codec@aa00000/status" 'direct-disabled') -ceq 'disabled') 'Direct node not disabled'
 Need ((A @('shell','test ! -e /sys/bus/platform/devices/aa00000.video-codec && test ! -d /sys/module/flame_venus_gate && test ! -d /sys/module/venus_core && test ! -d /sys/module/venus_dec && test ! -d /sys/module/venus_enc && test ! -d /sys/bus/platform/drivers/qcom-venus') 'no-early-venus' 8 -Optional).Code -eq 0) 'Already enumerated/registered; stop'
 Need ((S 'cat /proc/sys/kernel/modules_disabled' 'modules-allowed') -ceq '0') 'Module loading unavailable'
}
# R13 pre-Venus sleep diagnosis. No power settings, input injection, wake lock,
# forced lock/unlock, suspended-driver load, or deliberate DSP reset.
function Read-WakeState([string]$Label,[bool]$Keyguard=$false){
 # AOSP PowerManagerService.dumpInternal exposes mWakefulness globally.
 # Bound information to these few public-state fields; no app/wakelock list.
 $q=A @('shell','dumpsys power | grep -E ''^[[:space:]]*mWakefulness(Raw|Changing)?=|^[[:space:]]*mHalInteractiveModeEnabled='' | head -n 12') ('wake-'+$Label) 8 -Optional
 $state='UNKNOWN';$changing='UNKNOWN';$key='UNKNOWN'
 if($q.Code -eq 0){
  $raw=[regex]::Matches($q.Text,'(?m)^\s*mWakefulness(?:Raw)?=(Awake|Asleep|Dozing|Dreaming)\s*$')
  $values=@($raw|ForEach-Object{$_.Groups[1].Value}|Sort-Object -Unique)
  if($values.Count -eq 1){$state=$values[0]}
  $ch=[regex]::Matches($q.Text,'(?m)^\s*mWakefulnessChanging=(true|false)\s*$')
  $cv=@($ch|ForEach-Object{$_.Groups[1].Value}|Sort-Object -Unique)
  if($cv.Count -eq 1){$changing=$cv[0]}
 }
 if($Keyguard -and $state -ceq 'Awake'){
  # Optional exact Android policy cache, not a biometric/authentication claim.
  # If available and restricted, wait for the person to unlock. If absent,
  # report unknown; framework Awake and manual prompt remain independent.
  $w=A @('shell','dumpsys window policy | grep -E ''^[[:space:]]*(inputRestricted|deviceHasKeyguard|showing)=(true|false)$'' | head -n 16') ('keyguard-'+$Label) 8 -Optional
  if($w.Code -eq 0){
   $kv=@([regex]::Matches($w.Text,'(?m)^\s*inputRestricted=(true|false)\s*$')|ForEach-Object{$_.Groups[1].Value}|Sort-Object -Unique)
   if($kv.Count -eq 1){$key=if($kv[0] -ceq 'true'){'RESTRICTED'}else{'UNRESTRICTED'}}
  }
 }
 return [pscustomobject]@{state=$state;changing=$changing;keyguard=$key;code=$q.Code}
}
function Assert-AwakePM($Baseline,$Sample){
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
function Suspend-Counters([string]$Label){
 # Exact ACK PM_SLEEP sysfs attributes; rc0 increments only success, unlike
 # printk entry/exit printed even for freezer aborts. No writing sysfs.
 $cmd='printf mem_sleep=; cat /sys/power/mem_sleep || exit 1; printf pm_test=; cat /sys/power/pm_test || exit 1; for n in success fail failed_freeze failed_prepare failed_suspend failed_suspend_late failed_suspend_noirq failed_resume failed_resume_early failed_resume_noirq; do printf %s= $n; cat /sys/power/suspend_stats/$n || exit 1; done; printf slpi_crash_count=; cat /sys/devices/platform/soc/5c00000.remoteproc/flame_slpi_crash_count || exit 1'
 $q=S $cmd ('sleep-counters-'+$Label) 12
 $kv=@{}
 foreach($line in ($q -split '\r?\n')){
  Need ($line -cmatch '^([a-z_]+)=(.+)$') 'Malformed actual suspend counters'
  Need (!$kv.ContainsKey($Matches[1])) 'Duplicate actual suspend counter'
  $kv[$Matches[1]]=$Matches[2].Trim()
 }
 Need ($kv.ContainsKey('mem_sleep') -and $kv.mem_sleep -match '(?:^|\s)\[s2idle\](?:\s|$)') 'The system is not using actual s2idle; no PM mode changes'
 Need ($kv.ContainsKey('pm_test') -and $kv.pm_test -match '(?:^|\s)\[none\](?:\s|$)') 'PM test mode not confirmed none; no artificial suspend success'
 $out=[ordered]@{mem_sleep=$kv.mem_sleep;pm_test=$kv.pm_test}
 foreach($k in @('success','fail','failed_freeze','failed_prepare','failed_suspend','failed_suspend_late','failed_suspend_noirq','failed_resume','failed_resume_early','failed_resume_noirq','slpi_crash_count')){
  Need ($kv.ContainsKey($k) -and $kv[$k] -cmatch '^[0-9]{1,10}$') "Actual suspend counter unavailable: $k"
  $out[$k]=[long]$kv[$k]
 }
 Need ($out.slpi_crash_count -eq 0) 'Real SLPI crash count nonzero; STOP before Venus'
 return [pscustomobject]$out
}
function Gate-Ready([bool]$Unbound){
 Healthy
 Need ((S "tr -d '\000' < /proc/device-tree/soc@0/video-codec@aa00000/status" 'direct-okay') -ceq 'okay') 'DT transition absent'
 Need ((S 'cat /sys/module/flame_venus_gate/parameters/enumerate' 'gate-param') -ceq 'Y' -and (S 'cat /sys/module/flame_venus_gate/parameters/result' 'gate-actual-result') -ceq 'GREADY') 'Gate parameter and actual result not confirmed'
 $d=S 'dmesg' 'gate-dmesg' 12
 Need ($d -notmatch 'flame-venus-gate:.*GFAIL_STOP' -and [regex]::Matches($d,'flame-venus-gate:.*GREADY').Count -eq 1) 'Missing/duplicate GREADY or failure stop'
 Need ($d -match 'flame-venus-gate:.*NS fwspec=0x00602300') 'Exact NS fwspec not confirmed'
 $g=S 'readlink -f /sys/bus/platform/devices/aa00000.video-codec/iommu_group' 'group'
 Need ($g -cmatch '^/sys/kernel/iommu_groups/[0-9]+$') 'Actual IOMMU group missing'
 Need ((S "cat $g/type" 'group-type') -ceq 'DMA') 'Not strict DMA group'
 Need ((S "ls -1 $g/devices" 'group-exclusive') -ceq 'aa00000.video-codec') 'Not exclusive'
 $rs=S "cat $g/reserved_regions" 'group-reserved'
 Need ($rs -match '(?im)^0x0+\s+0x0*257fffff\s+reserved\s*$' -and $rs -match '(?im)^0x0*e0000000\s+0x0*ffffffff\s+reserved\s*$') 'Wrong reserved low/high IOVA regions'
 if($Unbound){Need ((A @('shell','test ! -L /sys/bus/platform/devices/aa00000.video-codec/driver && test ! -d /sys/module/venus_core && test ! -d /sys/module/venus_dec && test ! -d /sys/module/venus_enc') 'unbound-only' 8 -Optional).Code -eq 0) 'Unexpected driver registration'}
}
function Kernel-LastStamp([string]$Text){
 $max=-1.0
 foreach($m0 in [regex]::Matches($Text,'(?m)^\s*(?:<\d+>)?\[\s*(\d+\.\d+)\]')){
  $v=[double]::Parse($m0.Groups[1].Value,[Globalization.CultureInfo]::InvariantCulture)
  if($v -gt $max){$max=$v}
 }
 return $max
}
function Find-CoreRecord([object[]]$Rows,[string]$Pattern,[int]$After=-1,[int]$Before=2147483647){
 $found=@($Rows|Where-Object{$_.Message -cmatch $Pattern})
 Need ($found.Count -eq 1) "Core proof missing or duplicate: $Pattern"
 Need ($found[0].Index -gt $After -and $found[0].Index -lt $Before) "Core proof out of order: $Pattern"
 return $found[0]
}
function Verify-CoreProof {
 Need ($coreStart -ge $start -and $live.Host.Alive) 'Current core attempt or live recorder absent'
 # Wait only for host pump delivery, NOT for a new hardware operation.
 $text=''
 for($n=0;$n -lt 6;$n++){
  Need ($live.Host.Alive) 'Live kernel collector lost'
  $text=[FlameR13JointHost.Job]::ReadText($live.Out)
  if($text -match '(?m)^.*qcom-venus aa00000\.video-codec: SM8150 SYS_INIT_DONE acknowledged, profile=456\r?$'){break}
  Start-Sleep -Milliseconds 200
 }
 Need (@($text -split '\r?\n').Count -lt 50000) 'Live kernel log cap reached'
 $rows=@();$i=0
 foreach($line in ($text -split '\r?\n')){
  $i++
  $mt=[regex]::Match($line,'^\s*(?:<\d+>)?\[\s*(\d+\.\d+)\]\s+(.*)$')
  if(!$mt.Success){continue}
  $ts=[double]::Parse($mt.Groups[1].Value,[Globalization.CultureInfo]::InvariantCulture)
  $msg=$mt.Groups[2].Value
  if($ts -lt $coreStart -or $msg -cnotmatch '^(?:qcom-venus aa00000\.video-codec: |ueventd: .*aa00000\.video-codec/firmware/)'){continue}
  $rows+=[pscustomobject]@{Index=$i;Stamp=$ts;Message=$msg;Text=$line}
  Need ($rows.Count -le 160) 'Too many core-phase records; ambiguous proof'
 }
 Need ($rows.Count -ge 12) 'Incomplete current live core evidence'
 $prefix='^qcom-venus aa00000\.video-codec: '
 $phase=Find-CoreRecord $rows ($prefix+'SM8150 HFI4 IRIS1 explicit qtbl=456, CVP disabled$')
 $mdt=Find-CoreRecord $rows ($prefix+'SM8150 signed MDT load ret=0$') $phase.Index
 $pas=Find-CoreRecord $rows ($prefix+'SM8150 PAS auth/reset ret=0$') $mdt.Index
 $cp=Find-CoreRecord $rows ($prefix+'SM8150 VIDEO_VAR protection ret=0$') $pas.Index
 $dma1=Find-CoreRecord $rows ($prefix+'SM8150 DMA audit extent=3145728 pages=768 ret=0$') $cp.Index
 $dma2=Find-CoreRecord $rows ($prefix+'SM8150 DMA audit extent=4096 pages=1 ret=0$') $dma1.Index
 $queue=Find-CoreRecord $rows ($prefix+'SM8150 queue profile=456 header=288 extent=3145728 sfr=4096$') $dma2.Index
 $resume=Find-CoreRecord $rows ($prefix+'SM8150 SCM remote-state resume=1 ret=0$') $queue.Index
 $ctrl=Find-CoreRecord $rows ($prefix+'SM8150 CTRL_INIT complete profile=456 status=0x[0-9a-f]{1,8}$') $resume.Index
 $statusMatch=[regex]::Match($ctrl.Message,'status=0x([0-9a-f]{1,8})$')
 Need $statusMatch.Success 'Invalid actual CTRL_INIT status'
 [uint32]$ctrlStatus=[uint32]::Parse($statusMatch.Groups[1].Value,[Globalization.NumberStyles]::HexNumber,[Globalization.CultureInfo]::InvariantCulture)
 # Exact kernel tests: error status mask 0xfe is clear, INIT status bit 0 set.
 Need (($ctrlStatus -band 0xfe) -eq 0 -and ($ctrlStatus -band 1) -eq 1) 'Actual CTRL_INIT error bits or missing init bit'
 $mask=Find-CoreRecord $rows ($prefix+'SM8150 firmware decoder mask=0x701a$') $ctrl.Index
 # SYS_INIT completion depends on the decoder mask, not the independent
 # firmware image-version property callback. If version is present, verify it;
 # no wait or ordering against mask/SYS_INIT for this informational property.
 $sysinit=Find-CoreRecord $rows ($prefix+'SM8150 SYS_INIT_DONE acknowledged, profile=456$') $mask.Index
 $versions=@($rows|Where-Object{$_.Message -cmatch ($prefix+'SM8150 firmware version ')})
 if($versions.Count -gt 0){
  Need ($versions.Count -eq 1) 'Duplicate firmware version property'
  $version=Find-CoreRecord $rows ($prefix+'SM8150 firmware version 14:VIDEO\.IR\.1\.2-00053-PROD-1$') $ctrl.Index
 }
 Need ($sysinit.Stamp -ge $phase.Stamp -and $phase.Stamp -ge $coreStart) 'Wrong live core attempt timestamps'
 $allowed=@()
 # Every fallback (if used) must be unique, complete, ordered, for one
 # exact already-hashed basename, inside this attempt before signed MDT success.
 # Do NOT ignore any other error, -2, basename, timestamp or later reload.
 foreach($name in @('venus.mdt','venus.b00','venus.b01','venus.b02','venus.b03','venus.b04')){
  $e=[regex]::Escape($name)
  $fw='/devices/platform/soc/aa00000\.video-codec/firmware/'+$e
  $patterns=@(
   ($prefix+'Direct firmware load for '+$e+' failed with error -2$'),
   ($prefix+'Falling back to sysfs fallback for: '+$e+'$'),
   ("^ueventd: firmware: loading '$e' for '$fw'$"),
   ('^ueventd: found /vendor/firmware/'+$e+' for '+$fw+'$'),
   ('^ueventd: loading '+$fw+' took [0-9]+ms$')
  )
  $present=@($rows|Where-Object{
   $message=$_.Message
   @($patterns|Where-Object{$message -cmatch $_}).Count -gt 0
  })
  if($present.Count -eq 0){continue} # direct load may succeed without fallback
  $cursor=$phase.Index;$prior=$phase.Stamp;$first=$null
  # The first four records establish one exact firmware request/fallback
  # before MDT success. ueventd's timing log is written after completing the
  # sysfs request, so the kernel may already have returned from signed MDT.
  foreach($pattern in $patterns[0..3]){
   $entry=Find-CoreRecord $rows $pattern $cursor $mdt.Index
   Need ($entry.Stamp -ge $prior -and $entry.Stamp -le $mdt.Stamp) 'Firmware fallback timestamp order mismatch'
   if($null -eq $first){$first=$entry}
   $cursor=$entry.Index;$prior=$entry.Stamp
  }
  $timing=@($rows|Where-Object{$_.Message -cmatch $patterns[4]})
  if($timing.Count -gt 0){
   $entry=Find-CoreRecord $rows $patterns[4] $cursor
   Need ($entry.Stamp -ge $prior) 'Firmware fallback timing summary before found'
  }else{
   Step "Fallback timing summary for $name not yet in live capture; actual signed MDT/PAS/HFI success confirms completion, no extra wait."
  }
  $allowed+=$first.Text
 }
 # Commit the exact exceptions ONLY after complete signed MDT/PAS/HFI proof.
 $script:fallbackExempt=@($allowed)
 $script:coreProofVerified=$true
 $rows|ForEach-Object{$_.Text}|Set-Content -LiteralPath (Join-Path $run 'verified-core-live.txt') -Encoding UTF8
 $fallbackExempt|Set-Content -LiteralPath (Join-Path $run 'paired-fallback-exact-exceptions.txt') -Encoding UTF8
 Step "Verified same-attempt signed MDT/PAS/CP/DMA/CTRL_INIT/SYS_INIT_DONE; paired successful fallback exceptions=$($fallbackExempt.Count). Native frames still unproven."
}
function Check-Alerts([string]$Label){
 Need ($null -ne $live -and $live.Host.Alive) 'Live kernel collector lost'
 $current=S 'dmesg' ("alerts-"+$Label) 10
 $liveText=[FlameR13JointHost.Job]::ReadText($live.Out)
 Need (@($liveText -split '\r?\n').Count -lt 50000) 'Live kernel log cap reached; evidence incomplete'
 $kernelText=$liveText+"`n"+$current
 Need ($current -match '\[\s*\d+\.\d+\]') 'Cannot verify monotonic kernel evidence'
 Scan-KernelText $kernelText $Label
}
function Scan-KernelText([string]$kernelText,[string]$Label){
 $script:lastKernelText=$kernelText
 if($coreProofVerified){
  $starts=@(($kernelText -split '\r?\n')|Where-Object{$_ -cmatch 'qcom-venus aa00000\.video-codec: SM8150 HFI4 IRIS1 explicit qtbl='}|Sort-Object -Unique)
  $done=@(($kernelText -split '\r?\n')|Where-Object{$_ -cmatch 'qcom-venus aa00000\.video-codec: SM8150 SYS_INIT_DONE acknowledged'}|Sort-Object -Unique)
  Need ($starts.Count -eq 1 -and $done.Count -eq 1) 'Repeated/missing core initialization; no decoder continuation'
  # A later version callback is informational, but if captured must be unique
  # and match the same locked signed firmware image.
  $versions=@(($kernelText -split '\r?\n')|Where-Object{$_ -cmatch 'qcom-venus aa00000\.video-codec: SM8150 firmware version '}|Sort-Object -Unique)
  if($versions.Count -gt 0){
   Need ($versions.Count -eq 1 -and $versions[0] -cmatch 'qcom-venus aa00000\.video-codec: SM8150 firmware version 14:VIDEO\.IR\.1\.2-00053-PROD-1$') 'Unexpected firmware version property'
  }
 }

 $alerts=@()
 foreach($line in ($kernelText -split '\r?\n')){
  $t=[regex]::Match($line,'^\s*(?:<\d+>)?\[\s*(\d+\.\d+)\]')
  if($t.Success -and [double]::Parse($t.Groups[1].Value,[Globalization.CultureInfo]::InvariantCulture) -gt $start -and $line -match 'PM:.*(?:dpm_run_callback\(\):.*returns -[0-9]+|failed to (?:suspend|resume): error -[0-9]+)|error:.*(?:suspend|resume).*failed|Flame SEE sleepstate (?:clear|set) failed:|\bPM: suspend (?:entry\s*\(|exit\b)'){$alerts+=$line;continue}
  if($t.Success -and [double]::Parse($t.Groups[1].Value,[Globalization.CultureInfo]::InvariantCulture) -ge $start -and
    $line -match '(?i)kernel panic|watchdog.{0,80}(bite|fatal)|remoteproc.{0,100}(?:crash(?:ed| detected)|fatal|recover(?:ing|ed|y started)|subsystem restart)|(?:slpi|sdsp|5c00000\.remoteproc).{0,100}(?:crash(?:ed| detected)|fatal|forcing SLPI SSR|recover(?:ing|ed|y started))|arm-smmu.{0,80}fault|iommu.{0,80}fault|flame-venus-gate:.{0,80}GFAIL_STOP|venus.{0,120}(fatal|sys.?error|session.?error|timed? ?out|timeout|FAILED_(QUARANTINED|STOPPED)|PAS.{0,40}fail|firmware.{0,40}fail|HFI.{0,40}fail)|video-codec.{0,120}(fatal|session.?error|sys.?error|timeout|failed)|avc:.{0,200}denied.{0,200}(venus|video[0-9]+|video_device|video-codec)|qcom-venus aa00000\.video-codec: SM8150 (?:decoder release (?:failed\b|status=(?:-[0-9]+|[1-9][0-9]*)(?:\s|$)|outcome=(?!END status=0$).*)|HFI session wait failed\b|actual PAS stop ret=|PAS stop failed\b|retaining [0-9]+ MMAP buffers\b|source event invalid\b|unsupported sequence property\b|malformed sequence event\b|unknown actual source event\b|unexpected second source event\b)'){
    if($fallbackExempt -cnotcontains $line){$alerts+=$line}
  }
 }
 $alerts|Set-Content -LiteralPath (Join-Path $run ("alerts-"+$Label+".txt"))
 Need ($alerts.Count -eq 0) "New serious kernel alert before/at $Label; stop now"
}
function Native-EndRows([string]$Text,[double]$At){
 $ends=@()
 foreach($line in ($Text -split '\r?\n')){
  $t=[regex]::Match($line,'^\s*(?:<\d+>)?\[\s*(\d+\.\d+)\]')
  if($t.Success -and [double]::Parse($t.Groups[1].Value,[Globalization.CultureInfo]::InvariantCulture) -ge $At -and
     $line -cmatch 'qcom-venus aa00000\.video-codec: SM8150 decoder release outcome=END status=0$'){$ends+=$line}
 }
 return @($ends|Sort-Object -Unique)
}
# Read-only settings check. Does not prove that another policy won't sleep or lock the screen.
function Get-LongAwakeTimeout {
 $value=(A @('shell','settings get system screen_off_timeout') 'screen-off-timeout' 8 -Optional)
 Need ($value.Code -eq 0 -and $value.DrainComplete -and $value.Text -cmatch '^[0-9]{1,10}$') 'Screen timeout cannot be confirmed: set Display > Screen timeout to 10 minutes or longer before testing'
 $ms=[long]$value.Text
 Need ($ms -ge 600000 -and $ms -le 2147483647) 'Screen timeout below 10 minutes: manually change Display > Screen timeout before running, then unlock; no gate attempted'
 return $ms
}
function Claim-HostAttempt([string]$MarkerPath){
 # CreateNew wins across Windows processes using the same R15 folder.
 # If creation or close is uncertain never overwrite/remove the old marker.
 $f=[IO.File]::Open($MarkerPath,[IO.FileMode]::CreateNew,[IO.FileAccess]::Write,[IO.FileShare]::None)
 $f.Dispose()
}
function Build-GateDispatchCommand([string]$Boot,[string]$SystemPid,[long]$SystemStart,[string]$AttemptDir,[string]$StageDir,[string]$GateSha){
 Need ($Boot -cmatch '^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$' -and $SystemPid -cmatch '^[1-9][0-9]{0,9}$' -and $SystemStart -gt 0) 'Invalid gate dispatch identity'
 Need ($AttemptDir -ceq "/data/local/tmp/flame-venus-r15-$Boot" -and $StageDir -cmatch ('^/data/local/tmp/flame-venus-r15-stage-'+$Boot+'-[0-9a-f]{32}$')) 'Gate directories mismatch boot identity'
 Need ($GateSha -cmatch '^[a-f0-9]{64}$') 'Gate SHA absent'
 # Repeat actual framework awake/lock and identity in the same sole adb shell
 # that atomically claims the legacy per-boot remote marker and calls insmod.
 # No double quotes in the remote command (host process transport forbids them).
 # grep/sort + unquoted word splitting intentionally reject missing or conflicting
 # values (POSIX test sees too many arguments and exits nonzero).
 $wake='test x$(dumpsys power | grep -E ''^[[:space:]]*mWakefulness(Raw)?=(Awake|Asleep|Dozing|Dreaming)[[:space:]]*$'' | sed ''s/.*=//'' | sort -u) = xAwake'
 $changing='test x$(dumpsys power | grep -E ''^[[:space:]]*mWakefulnessChanging=(true|false)[[:space:]]*$'' | sed ''s/.*=//'' | sort -u) = xfalse'
 $lock='test x$(dumpsys window policy | grep -E ''^[[:space:]]*inputRestricted=(true|false)[[:space:]]*$'' | sed ''s/.*=//'' | sort -u) = xfalse'
 $steps=@(('test x$(cat /proc/sys/kernel/random/boot_id) = x'+$Boot),('test x$(pidof system_server) = x'+$SystemPid),('test x$(awk ''{print $22}'' /proc/'+$SystemPid+'/stat) = x'+$SystemStart), 'test x$(getenforce) = xEnforcing', 'test x$(id -u) = x0', 'test x$(getprop ro.product.vendor.device) = xflame', 'test x$(getprop sys.boot_completed) = x1', 'test x$(cat /proc/sys/kernel/modules_disabled) = x0', 'test x$(tr -d ''\000'' < /proc/device-tree/soc@0/video-codec@aa00000/status) = xdisabled', $wake,$changing,$lock, 'test ! -e /sys/bus/platform/devices/aa00000.video-codec && test ! -L /sys/bus/platform/devices/aa00000.video-codec && test ! -d /sys/bus/platform/drivers/qcom-venus && test ! -d /sys/module/flame_venus_gate && test ! -d /sys/module/venus_core && test ! -d /sys/module/venus_dec && test ! -d /sys/module/venus_enc', 'test -r /proc/modules && ! grep -E ''^(flame_venus_gate|venus_core|venus_dec|venus_enc) '' /proc/modules', ('test x$(stat -c %u:%a '+$StageDir+') = x0:700'), ('test x$(sha256sum '+$StageDir+'/flame_venus_gate.ko | awk ''{print $1}'') = x'+$GateSha), 'umask 077',("mkdir $AttemptDir"), 'echo R15_GATE_REMOTE_CLAIMED',("insmod $StageDir/flame_venus_gate.ko enumerate=1"),'echo R15_GATE_INSMOD_RETURNED')
 return $steps -join ' && '
}
function Gate-DispatchOutcome($Result){
 # Receipt text isn't GREADY. Success still requires actual hardware logs.
 $lines=@($Result.Text -split '\r?\n'|Where-Object{$_})
 $claim=@($lines|Where-Object{$_ -ceq 'R15_GATE_REMOTE_CLAIMED'}).Count
 $returned=@($lines|Where-Object{$_ -ceq 'R15_GATE_INSMOD_RETURNED'}).Count
 if($Result.Code -eq 0 -and $Result.DrainComplete -and $lines.Count -eq 2 -and $lines[0] -ceq 'R15_GATE_REMOTE_CLAIMED' -and $lines[1] -ceq 'R15_GATE_INSMOD_RETURNED'){return 'INSMOD_RETURNED_UNVERIFIED'}
 if($claim -eq 1 -and $returned -eq 0){return 'REMOTE_CLAIMED_UNVERIFIED'}
 return 'REQUESTED_UNKNOWN'
}
function Preserve {
 [void](A @('shell','dmesg') 'failure-final-dmesg' 8 -Optional)
 [void](A @('shell','cat /proc/sys/kernel/random/boot_id; cat /proc/uptime; pidof system_server; getprop sys.boot_completed; uname -r; getenforce; for n in /sys/class/remoteproc/remoteproc*; do cat $n/name $n/state; done') 'failure-final-state' 8 -Optional)
 $bootNow=A @('shell','cat /proc/sys/kernel/random/boot_id') 'failure-boot-id' 5 -Optional
 if($bootNow.Code -ne 0 -or $bootNow.Text -ceq $boot -or $bootNow.Text -cnotmatch '^[0-9a-f-]{36}$'){return}
 # Only a changed physical kernel boot could make pstore relevant here.
 $r=A @('shell','ls -1 /sys/fs/pstore') 'pstore-names' 5 -Optional
 if($r.Code -eq 0){foreach($n in @($r.Text -split '\r?\n'|Select-Object -First 8)){if($n -cmatch '^(?:dmesg|console)-ramoops[A-Za-z0-9_.-]{0,64}$'){[void](A @('pull',"/sys/fs/pstore/$n",(Join-Path $run $n)) 'pstore-copy' 6 -Optional)}}}
}
try{
 # Anchor candidate lock from root's independently published exact digest;
 # do not trust an arbitrary self-consistent file or older R7 boot.
 $guards+=@(Get-KitGuards $release)
 $lockPath=Join-Path $root 'candidate-lock.json'
 $len=(Get-Item -LiteralPath $lockPath).Length
 Need ($len -gt 100 -and $len -lt 8192) 'Bad candidate lock size'
 $expected=$candidatePin
 $lg=Open-ExactFile $lockPath $expected $len;$guards+=[pscustomobject]@{Stream=$lg;Path=$lockPath;Hash=$expected}
 $rd=[IO.StreamReader]::new($lg,[Text.Encoding]::UTF8,$true,4096,$true);try{$m=$rd.ReadToEnd()|ConvertFrom-Json}finally{$rd.Dispose()}
 Assert-Fields $m @('schema','reviewed','kernel_release','dt_mode','profile','files','vendor_payloads')
 Need ($m.schema -eq 1 -and $m.reviewed -eq $true -and $m.kernel_release -ceq $release.kernel_release -and $m.dt_mode -ceq 'direct-disabled' -and [string]$m.profile -ceq '456') 'Wrong or unreviewed candidate lock'
 $paths=@('modules/flame_venus_gate.ko','modules/venus-core.ko','modules/venus-dec.ko','Venus/venus-firmware.sha256','R15Awake/SensorGuard.ps1','R15Awake/SensorIntegration.ps1','R15Awake/PublicProof.ps1','Public/FlamePublicAvcProof.apk','Check-R15-Airbrush.py','r13_evidence_base.py','r15-airbrush-reference.dtb','Test-R15-Camera.ps1','Camera/FlameYuvProof.apk')
 Assert-Fields $m.files $paths
 Need ($m.files.'Venus/venus-firmware.sha256' -ceq '__PIN_FIRMWARE_MANIFEST_SHA256__') 'Original signed firmware manifest changed'
 foreach($p in $paths){$path=Join-Path $root $p;$sha=[string]$m.files.PSObject.Properties[$p].Value;$g=Open-ExactFile $path $sha (Get-Item -LiteralPath $path).Length;$guards+=[pscustomobject]@{Stream=$g;Path=$path;Hash=$sha}}
 . (Join-Path $root 'R15Awake/PublicProof.ps1')
 Need ((A @('get-state') 'adb-state').Text -ceq 'device') 'ADB device unauthorized/offline'
 $boot=S 'cat /proc/sys/kernel/random/boot_id' 'initial-boot'
 Need ($boot -cmatch '^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$') 'Invalid boot ID'
 $systemPid=S 'pidof system_server' 'initial-system-server-pid'
 Need ($systemPid -cmatch '^[1-9][0-9]{0,9}$') 'Invalid system_server PID'
 $initialUid=S 'id -u' 'initial-uid'
 Need ($initialUid -cmatch '^[0-9]+$') 'Initial uid invalid'
 Need ($initialUid -ceq '0') 'Existing authorized adb root required for R13; STOP without adbd restart'
 $systemStart=Current-SystemStart;$canPreserve=$true
 $slot=S 'getprop ro.boot.slot_suffix' 'initial-slot'
 Need (@('_b','b') -ccontains $slot) 'Expected active Android B slot'
 Base-Identity
 Need ((S 'getprop ro.product.vendor.device' 'board') -ceq 'flame') 'Wrong board'
 $up=(S 'cat /proc/uptime' 'uptime') -split '\s+'
 Need ([double]::Parse($up[0],[Globalization.CultureInfo]::InvariantCulture) -gt 0) 'Invalid boot uptime'
 $marker=Join-Path $logRoot ("boot-"+$boot+".gate-attempted")
 Need (!(Test-Path -LiteralPath $marker)) 'Gate attempt already recorded for this boot; never delete to retry'
 $remote="/data/local/tmp/flame-venus-r15-$boot"
 Need ((A @('shell',"test ! -e $remote && test ! -L $remote") 'no-remote-attempt-marker' 8 -Optional).Code -eq 0) 'Remote gate marker already present; no retry'
 if($Mode -ceq 'Awake'){
  Step 'Awake-only: keep screen ON and the phone UNLOCKED until completion; use it to prevent the screen timing out. No sleep test or power-management fix is claimed.'
 }else{
  Step 'NATIVE-ONLY: SSC/camera stability NOT tested or claimed.'
 }
 $stage='awake-baseline'
 Check-Hash '/sys/kernel/notes' '__PIN_KERNEL_NOTES_SHA256__'
 Need-Awake 'initial'
 $script:pmBaseline=Suspend-Counters 'baseline'
 $script:pmBaseline|ConvertTo-Json|Set-Content -LiteralPath (Join-Path $run 'awake-pm-baseline.json') -Encoding UTF8
 Step 'Close all camera/video clients. No automatic app launch or adb root/unroot.'
 Healthy;No-Early
 $stage='pre-enumeration'
 # Exact release-specific vendor hashes: pinned by external candidate-lock SHA.
 $vendorPaths=@($m.vendor_payloads.PSObject.Properties.Name)
 Need ($vendorPaths.Count -gt 0 -and $vendorPaths.Count -le 64) 'Missing/excessive exact vendor payload list'
 foreach($vp in $vendorPaths){Need ($vp -cmatch '^/vendor/[A-Za-z0-9_./@-]+$' -and $vp -notmatch '\.\.') 'Bad vendor path lock';$vh=[string]$m.vendor_payloads.PSObject.Properties[$vp].Value;Need ($vh -cmatch '^[0-9a-f]{64}$') 'Bad vendor payload SHA';Check-Hash $vp $vh}
 Check-Hash '/vendor/lib64/libflame_chre_sdsp.so' '__PIN_CHRE_BRIDGE_SHA256__'
 $firmware=Get-Content -LiteralPath (Join-Path $root 'Venus/venus-firmware.sha256')
 Need (@($firmware).Count -eq 6) 'Original signed firmware manifest not complete'
 foreach($line in $firmware){Need ($line -cmatch '^([a-f0-9]{64})  (venus\.(?:mdt|b0[0-4]))$') 'Bad firmware manifest';$sha=$Matches[1];$name=$Matches[2];Check-Hash "/vendor/firmware/$name" $sha}
 $stage='public-preflight'
 $publicState=Initialize-R15Public
 if($ProcessedCamera){$cameraApk=Join-Path $root 'Camera/FlameYuvProof.apk';$ci=A @('install','-r',$cameraApk) 'install-reviewed-optional-camera-app' 60;Need ($ci.Text -match '(?m)^Success\s*$') 'Optional camera proof app install failed before hardware';Same-Boot}
 Healthy;No-Early;Need-Awake 'before-airbrush'
 $stage='airbrush'
 $py=Get-Command 'py.exe' -CommandType Application -ErrorAction SilentlyContinue
 if($null -eq $py){Need (!$Airbrush) 'Python launcher py.exe required for explicit Airbrush detection; STOP before PON';$airbrushStatus='SKIPPED_NO_PYTHON'}else{
  $abfile=Join-Path $root 'Check-R15-Airbrush.py'
  $ab= & $py.Source -3 $abfile --serial $Serial 2> (Join-Path $run 'airbrush-readonly.err');$abrc=[int]$LASTEXITCODE
  $abText=($ab -join "`n");$abText|Set-Content -LiteralPath (Join-Path $run 'airbrush-readonly.json') -Encoding UTF8
  Need ($abrc -eq 0) 'Airbrush read-only state/identity unavailable; STOP before Venus'
  $st=$abText|ConvertFrom-Json
  Need ($st.kernel_matches -eq $true -and $st.selinux -ceq 'Enforcing' -and $st.previous_result -cnotmatch '^quarantined ') 'Airbrush previously quarantined or kernel/security mismatch'
  $airbrushStatus='READ_ONLY_NO_PHYSICAL_CLAIM'
  if($Airbrush){
   Need-Awake 'airbrush-identify';Healthy;No-Early
   $ab= & $py.Source -3 $abfile --serial $Serial --identify --reviewed-cold 2> (Join-Path $run 'airbrush-identify.err');$abrc=[int]$LASTEXITCODE
   $abText=($ab -join "`n");$abText|Set-Content -LiteralPath (Join-Path $run 'airbrush-identify.json') -Encoding UTF8
   Need ($abrc -in @(0,2) -and $abText) 'Airbrush attempt unknown; STOP before Venus'
   $st=$abText|ConvertFrom-Json
   if($abrc -eq 0 -and $st.new_hardware_test -eq $true -and $st.actual_identity_result -cmatch '^pmic-revision-observed 0x[0-9a-f]{2} and cold-restored$'){$airbrushStatus='ACTUAL_PMIC_ID_COLD_RESTORED_NOT_ACCELERATOR'}
   elseif($st.stopped_before_pon -eq $true -and $st.previous_result -ceq 'unverified -61 stage=not-attempted'){$airbrushStatus='STOPPED_BEFORE_PON_NO_HARDWARE';Step 'Airbrush refused before physical power; no hardware claim. Continuing only with independent kernel Venus admission.'}
   else{throw 'Airbrush physical result not clean/cold-restored; STOP before Venus (no retry).'}
  }
 }
 Same-Boot;Healthy;No-Early;Need-Awake 'after-airbrush'
 # Optional read-only GNSS HAL status (never emits location coordinates or claims fix).
 if($GNSS){$q=A @('shell','lshal | grep -E ''android\.hardware\.gnss@|android\.hardware\.gnss\.IGnss'' | head -n 16') 'gnss-hal-readonly' 12 -Optional;$gnssStatus=if($q.Code -eq 0 -and $q.Text -match 'gnss'){'HAL_LISTED_FIX_UNTESTED'}else{'HAL_STATUS_UNPROVEN'}}
 if($Mode -ceq 'Awake'){
  $stage='sensor-stability';$sensorStatus='UNPROVEN_OR_FAILED'
  . (Join-Path $root 'R15Awake/SensorIntegration.ps1')
  Step 'Start passive sensor observation: verify exact SSC table, HAL and same boot continuously during awake native/C2.'
  $sg=Start-R10SensorGuard (Join-Path $root 'R15Awake/SensorGuard.ps1') (Join-Path $run 'sensor-guard') $adb $Serial $release.kernel_release $boot $systemPid 420
  $baselineWatch=[Diagnostics.Stopwatch]::StartNew();$baselineReady=$false
  while($baselineWatch.ElapsedMilliseconds -lt 90000){
   Need $sg.Job.Alive 'Sensor guard exited before observation'
   $st=Read-GuardJson (Join-Path $sg.Dir 'guard-status.json')
   if($null -ne $st){
    Need ($st.state -cne 'STOP') ("Sensor guard STOP: "+$st.reason)
    if(@('OBSERVING','READY') -ccontains $st.state){Assert-GuardState $sg $st $st.state;$baselineReady=$true;break}
   }
   Start-Sleep -Milliseconds 500
  }
  Need $baselineReady 'Sensor guard initial baseline unavailable'

 }
 $stage='pre-enumeration'
 Healthy;No-Early
 # Recheck marker after any earlier camera/guard work, before kernel mutation.
 Need (!(Test-Path -LiteralPath $marker)) 'Gate attempt already recorded for this boot'
 Need ((A @('shell',"test ! -e $remote && test ! -L $remote") 'no-remote-attempt-marker-final' 8 -Optional).Code -eq 0) 'Remote gate marker already present; no retry'
 $past=S 'dmesg' 'before-awake-dmesg' 10
 Need ($past -notmatch 'flame-venus-gate:.*(?:G0 explicit|GREADY|GFAIL_STOP)') 'Previous gate activity in same boot; no retry'
 # Compare printk timestamps only to same-clock pre-gate printk anchor, not BOOTTIME uptime.
 $start=-1.0
 foreach($t in [regex]::Matches($past,'(?m)^\s*(?:<\d+>)?\[\s*(\d+\.\d+)\]')){$x=[double]::Parse($t.Groups[1].Value,[Globalization.CultureInfo]::InvariantCulture);if($x -gt $start){$start=$x}}
 Need ($start -ge 0) 'No valid pre-awake printk timestamp anchor'
 # Start continuous dmesg to PC BEFORE staging or any insmod; no dmesg -c.
 $live=Start-HostAdb @('shell','dmesg -w | head -n 50000') 'kernel-live';Start-Sleep -Milliseconds 700
 Need ($live.Host.Alive -and (Test-Path -LiteralPath $live.Out) -and (Get-Item -LiteralPath $live.Out).Length -gt 0) 'Cannot verify live kernel collector'
 $stage='awake-pre-enumeration'
 [ordered]@{scope='no physical sleep requested';status='NOT_TESTED';cycles=@()}|ConvertTo-Json -Depth 4|Set-Content -LiteralPath (Join-Path $run 'sensor-sleep.json') -Encoding UTF8
 Healthy;No-Early;Need-Awake 'pre-enumeration';Check-Alerts 'awake-pre-enumeration'
 $stage='pre-enumeration'
 [void](S 'cat /proc/uptime' 'pre-gate-uptime')
 # Staging is intentionally distinct from the old irreversible per-boot
 # host + remote attempt markers. Creating only this unique directory loads nothing.
 $stage='stage-only'
 $stageRemote="/data/local/tmp/flame-venus-r15-stage-$boot-"+[guid]::NewGuid().ToString('N')
 $stageState='CREATE_REQUESTED'
 [void](A @('shell',"umask 077; mkdir $stageRemote") 'create-stage-only-dir' 8)
 $stageState='CREATED'
 foreach($name in @('flame_venus_gate.ko','venus-core.ko','venus-dec.ko')){
  $local=Join-Path $root ("modules/"+$name);$sha=[string]$m.files.PSObject.Properties["modules/$name"].Value
  [void](A @('push',$local,"$stageRemote/$name") 'stage-reviewed-module' 15)
  [void](A @('shell',"chmod 400 $stageRemote/$name") 'read-only-module' 8)
  Check-Hash "$stageRemote/$name" $sha
 }
 $stageState='HASH_VERIFIED'
 Healthy;No-Early;Need-Awake 'before-gate';Check-Alerts 'before-gate'
 # No previously spent gate is replayed by V2, including old R15 attempts.
 Need (!(Test-Path -LiteralPath $marker)) 'Gate attempt already recorded for this boot; never delete to retry'
 Need ((A @('shell',"test ! -e $remote && test ! -L $remote") 'no-remote-attempt-marker-dispatch' 8 -Optional).Code -eq 0) 'Remote gate marker already present; no retry'
 if($Mode -ceq 'Awake'){Request-R10SensorStage $sg 'before-gate'}
 $stage='enumerate';Step 'ONE direct enumeration; no PAS/MMIO until GREADY. Now check screen unlocked.'
 Check-Hash "$stageRemote/flame_venus_gate.ko" ([string]$m.files.'modules/flame_venus_gate.ko')
 $gateCommand=Build-GateDispatchCommand $boot $systemPid $systemStart $remote $stageRemote ([string]$m.files.'modules/flame_venus_gate.ko')
 Need-Awake 'dispatch-gate'
 # Local CreateNew and same old remote mkdir are independent atomic gates;
 # both are permanent. No device retry after local marker or ambiguous execution.
 $hostMarkerState='CLAIM_REQUESTED'
 Claim-HostAttempt $marker
 $hostMarkerState='COMMITTED';$attempted=$true
 $gateDispatchState='REQUESTED_UNKNOWN'
 $gateResult=A @('shell',$gateCommand) 'insmod-gate-once' 35 -Optional
 $gateDispatchState=Gate-DispatchOutcome $gateResult
 Need ($gateDispatchState -ceq 'INSMOD_RETURNED_UNVERIFIED') 'Gate dispatch not fully confirmed; retain markers, no retry'
 Gate-Ready $true;Healthy;Check-Alerts 'after-gate'
 $gateDispatchState='GREADY'
 if($Mode -ceq 'Awake'){Request-R10SensorStage $sg 'after-gate'}
 $stage='core';Need-Awake 'before-core';Step 'GREADY + exclusive strict DMA confirmed. Load native core profile456 once.'
 Check-Hash "$stageRemote/venus-core.ko" ([string]$m.files.'modules/venus-core.ko')
 # Timestamp anchor in the same printk clock, before this sole core load.
 $coreStart=Kernel-LastStamp (S 'dmesg' 'before-core-phase-dmesg' 10)
 Need ($coreStart -ge $start -and $live.Host.Alive) 'Cannot anchor exact current core attempt'
 Need-Awake 'dispatch-core'
 [void](A @('shell',"insmod $stageRemote/venus-core.ko flame_sm8150_decode=1 flame_sm8150_qtbl=456") 'insmod-core-once' 35)
 Same-Boot
 Need ((S 'cat /sys/bus/platform/devices/aa00000.video-codec/flame_status' 'hfi-status') -ceq 'HFI_READY_UNVERIFIED_FRAME profile=456') 'HFI not ready; no decoder load'
 Need ((S 'readlink -f /sys/bus/platform/devices/aa00000.video-codec/driver' 'driver') -match '/qcom-venus$') 'Physical driver not bound'
 Need ((S 'cat /sys/module/venus_core/parameters/flame_sm8150_decode' 'decode-optin') -ceq 'Y' -and (S 'cat /sys/module/venus_core/parameters/flame_sm8150_qtbl' 'profile') -ceq '456') 'Core params mismatch'
 Healthy;Verify-CoreProof;Check-Alerts 'after-core'
 if($Mode -ceq 'Awake'){Request-R10SensorStage $sg 'after-core'}
 Need ((A @('shell','test ! -d /sys/module/venus_dec && test ! -d /sys/module/venus_enc') 'no-auto-decoder-before-load' 8 -Optional).Code -eq 0) 'Unexpected preloaded decoder/encoder; no manual load'
 $stage='decoder';Need-Awake 'before-decoder';Step 'Load the single real decoder with immutable public access, not encoder.'
 Check-Hash "$stageRemote/venus-dec.ko" ([string]$m.files.'modules/venus-dec.ko')
 Need-Awake 'dispatch-decoder'
 [void](A @('shell',"insmod $stageRemote/venus-dec.ko flame_android_c2=1") 'insmod-decoder-once' 25)
 Gate-Ready $false;Healthy
 $opt=S 'cat /sys/module/venus_dec/parameters/flame_android_c2' 'android-c2-immutable-on'
 Need ($opt -ceq 'Y') 'Reviewed immutable Android C2 access not enabled'
 Need ((A @('shell','test -d /sys/module/venus_dec && test ! -d /sys/module/venus_enc') 'decoder-only' 8 -Optional).Code -eq 0) 'Native decoder/encoder state mismatch'
 $nodes=@()
 $inventory=S 'for n in /sys/class/video4linux/video*; do [ -r $n/name ] || continue; echo ${n##*/}:$(cat $n/name):$(readlink -f $n/device); done' 'exact-physical-decoder'
 foreach($line in ($inventory -split '\r?\n')){if($line -cmatch '^(video[0-9]{1,3}):qcom-venus-decoder:.*/aa00000\.video-codec(?:/.*)?$'){$nodes+=('/dev/'+$Matches[1])}}
 Need ($nodes.Count -eq 1 -and $nodes[0] -cmatch '^/dev/video[0-9]{1,3}$') 'Expected exactly one physical reviewed Venus node';$node=$nodes[0]
 Check-Alerts 'after-decoder'
 if($Mode -ceq 'Awake'){Request-R10SensorStage $sg 'after-decoder'}
 $stage='public-codec2';Need-Awake 'before-public-enable';Healthy
 Request-R10SensorStage $sg 'before-public-enable'
 $publicOptin=$true;$publicStatus='UNPROVEN_OR_FAILED'
 $publicResult=Invoke-R15Public $publicState ($node.Substring(5))
 Need ($null -ne $publicResult -and $publicResult.end_count -eq 1 -and $publicResult.anchor -ge $coreStart) 'Public application proof or actual firmware END missing'
 $publicEndCount=[int]$publicResult.end_count;$publicStatus='PASS_EXPLICIT_PUBLIC_AVC_24'
 Request-R10SensorStage $sg 'after-public-app';Healthy;Check-Alerts 'after-public-app'
 $stage='camera'
 if($ProcessedCamera){
  $cameraStatus='UNPROVEN_OR_FAILED'
  Step 'Public AVC session released. Close the proof app, then use the ordinary Flame YUV Proof camera prompt. No GCam RAW/recording claim.'
  & powershell.exe -NoProfile -ExecutionPolicy Bypass -File (Join-Path $root 'Test-R15-Camera.ps1') -Serial $Serial -ProcessedProof -ExpectedYuvApkSHA ([string]$m.files.'Camera/FlameYuvProof.apk') -OutputDir (Join-Path $run 'camera')
  Need ($LASTEXITCODE -eq 0) 'Processed Camera2 diagnostic not proven; actual public AVC result retained'
  $cameraStatus='PASS_PROCESSED_CAMERA2_RAW_GCAM_UNPROVEN';Healthy;Check-Alerts 'after-camera'
 }else{$cameraStatus='SKIPPED_OPTIONAL'}
 $stage='sensor-stability';Step 'Finish remaining continuous observation; no further hardware operation.'
 Wait-R10SensorReady $sg;Complete-R10SensorGuard $sg;$sgDone=$true;$sensorStatus='PASS_AWAKE_OBSERVED_WINDOW'
 Healthy;Check-Alerts 'final-public';Assert-R15PublicService $publicState -RequireReady
 $lastSnapshot=S 'dmesg' 'final-public-dmesg' 8
 Same-Boot
 $liveFile=$live.Out;$liveWasAlive=$live.Host.Alive;$liveEnd=$live.Host.End(0,$true)
 Need ($liveWasAlive -and !$liveEnd.NaturalExit -and $liveEnd.DrainComplete -and $liveEnd.Exited) 'Live kernel final drain unverified';$live=$null
 $drainedText=[FlameR13JointHost.Job]::ReadText($liveFile)
 Need (@($drainedText -split '\r?\n').Count -lt 50000) 'Live kernel log cap reached'
 Scan-KernelText ($lastKernelText+"`n"+$lastSnapshot+"`n"+$drainedText) 'final-drained'
 $endRows=@(Native-EndRows $lastKernelText ([double]$publicResult.anchor));Need ($endRows.Count -eq 1) 'Actual app firmware END missing or duplicate in final live evidence';$publicEndCount=$endRows.Count
 $endRows|Set-Content -LiteralPath (Join-Path $run 'public-end-ack.txt') -Encoding UTF8
 $stage='done'
 [ordered]@{status='PASS_EXPLICIT_PUBLIC_AVC_24';scope='awake explicit ordinary Android app only';stage_only_state=$stageState;stage_only_dir=$stageRemote;host_marker_state=$hostMarkerState;gate_dispatch_state=$gateDispatchState;public_codec2=$publicStatus;public_end_count=$publicEndCount;airbrush=$airbrushStatus;camera=$cameraStatus;gnss=$gnssStatus;sensor_stability=$sensorStatus;sensor_sleep='NOT_TESTED';kernel_release=$release.kernel_release;boot_id=$boot;system_server_pid=$systemPid;system_server_start_ticks=$systemStart;node=$node;candidate_lock_sha256=$expected;core_proof_verified=$coreProofVerified;default_codec_selection='UNCHANGED';hardware_encoder='NOT_TESTED';automatic_boot='NOT_ENABLED'}|ConvertTo-Json|Set-Content -LiteralPath (Join-Path $run 'summary.json') -Encoding UTF8
 $finished=$true
} catch {
 Step ("STOP at "+$stage+": "+$_.Exception.Message)
 if($publicOptin){try{Same-Boot;[void](S 'setprop vendor.flame.venus.public.enable 0' 'withdraw-unproven-public-optin');Need ((S 'getprop vendor.flame.venus.public.enable' 'withdraw-readback') -ceq '0') 'Opt-in withdrawal unverified';Step 'Future public opens withdrawn only; no active actor reset.'}catch{Step 'Opt-in withdrawal unverified; no retry, do not reopen codec.'}}
 if($canPreserve){try{Preserve}catch{Step 'Device unavailable; PC live dmesg retained. Collect pstore after safe MANUAL RAM recovery if needed.'}}
 [ordered]@{status='STOP';reason=$_.Exception.Message;stage=$stage;stage_only_state=$stageState;stage_only_dir=$stageRemote;host_marker_state=$hostMarkerState;gate_dispatch_state=$gateDispatchState;public_codec2=$publicStatus;public_end_count=$publicEndCount;airbrush=$airbrushStatus;camera=$cameraStatus;gnss=$gnssStatus;sensor_stability=$sensorStatus;sensor_sleep='NOT_TESTED';boot_id=$boot;system_server_pid=$systemPid;system_server_start_ticks=$systemStart;attempted=$attempted;core_proof_verified=$coreProofVerified;automatic_boot='NOT_ENABLED'}|ConvertTo-Json|Set-Content -LiteralPath (Join-Path $run 'summary.json') -Encoding UTF8
} finally {
 if(!$sgDone -and $null -ne $sg){Cancel-R10SensorGuard $sg}
 Stop-Host $live
 foreach($g in $guards){try{$g.Stream.Dispose()}catch{}}
 Step "Local evidence: $run. Marker/modules retained intentionally; no unload, retry, reset, reflash or reboot performed."
 # Zip this run only, including failed preflight/partial evidence.
 Write-EvidenceZip
}
if(!$finished){exit 1}
exit 0
