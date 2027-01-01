#requires -Version 5.1
# R16 420-second actual awake stability, optional one-way Airbrush/native/public stage qualification.
# Historical soft restart may already have occurred; current desktop and DSPs must be stable.
# No flash/fastboot, reboot, reset, unbind or retry. Default passive only.
[CmdletBinding()]
param(
 [Parameter(Mandatory=$true)][ValidatePattern('^[A-Za-z0-9][A-Za-z0-9_.:-]*$')][string]$Serial,
 [ValidateSet('Awake')][string]$Mode='Awake',
 [Parameter(Mandatory=$true)][switch]$Reviewed,
 [switch]$Airbrush,
 [switch]$NativeDecoder,
 [switch]$NativeEncoder,
 [switch]$PublicDecoder,
 [ValidatePattern('^[0-9a-f-]{36}$')][string]$ExpectedBoot
)
$ErrorActionPreference='Stop'
$root=$PSScriptRoot
$logRoot=Join-Path $root 'VenusLogs';[void](New-Item -ItemType Directory -Force -Path $logRoot)
$run=Join-Path $logRoot ('R16-Joint-'+$Mode+'-'+(Get-Date -Format 'yyyyMMdd-HHmmss')+'-'+[guid]::NewGuid().ToString('N').Substring(0,6))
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
 if(!$Reviewed){throw 'Explicit -Reviewed required. Default is passive only.'}
 # Root final integrator must replace both placeholders. No unreviewed locks.
 $commonPin='COMMON_PIN_PLACEHOLDER'
 $candidatePin='CANDIDATE_PIN_PLACEHOLDER'
 if($commonPin -cnotmatch '^[0-9a-f]{64}$' -or $candidatePin -cnotmatch '^[0-9a-f]{64}$'){throw 'UNFINALIZED R13 source template. STOP before any ADB operation.'}
 $common=Join-Path $PSScriptRoot 'Common.ps1'
 if((Get-FileHash -LiteralPath $common -Algorithm SHA256).Hash.ToLowerInvariant() -cne $commonPin){throw 'Wrong R16 kit Common.ps1; STOP.'}
 . $common
 $release=Get-ReleaseLock
 if($release.kernel_release -cne '6.18.39-4k-g3dd93d5f1d92-dirty-f25-r16-late-joint'){throw 'Wrong release version; STOP.'}
 $root=$script:PackageRoot
 $adb=Join-Path (Split-Path -Parent $root) 'adb.exe'
 if(!(Test-Path -LiteralPath $adb -PathType Leaf)){throw 'Place Flame-R16 inside original platform-tools (adb.exe one level above).'}
 Remove-Item Env:ANDROID_SERIAL -ErrorAction SilentlyContinue
}catch{
 [ordered]@{status='STOP';scope=$Mode;stage='local-preflight';reason=$_.Exception.Message;native_status='NOT_TESTED';sensor_stability='NOT_TESTED';sensor_sleep='NOT_TESTED';camera_status='NOT_TESTED';local_codec2='NOT_TESTED';android_codec2='OFF_UNPROVEN'}|ConvertTo-Json|Set-Content -LiteralPath (Join-Path $run 'summary.json') -Encoding UTF8
 Write-Warning ("STOP local preflight: "+$_.Exception.Message)
 Write-EvidenceZip
 exit 1
}
$script:seqNum=0;$live=$null;$guards=@();$boot='';$systemPid='';$slot='';$remote='';$attempted=$false;$finished=$false;$stage='preflight';$systemStart=-1;$canPreserve=$false;$coreStart=-1.0;$fallbackExempt=@();$coreProofVerified=$false;$sg=$null;$sgDone=$false;$motionCode=-1;$sensorStatus='NOT_TESTED';$cameraStatus='NOT_TESTED';$nativeStatus='NOT_TESTED';$nativeExit=-1;$nativeResultStatus='MISSING';$nativeStart=-1.0;$lastKernelText='';$nativeEndCount=0;$publicState=$null;$publicResult=$null;$publicStatus='NOT_TESTED';$publicEndCount=0;$airbrushStatus='NOT_TESTED';$gnssStatus='NOT_TESTED';$publicOptin=$false;$stageRemote='';$stageState='NOT_CREATED';$hostMarkerState='NOT_COMMITTED';$gateDispatchState='NOT_REQUESTED';$localC2Status='NOT_TESTED';$localC2Exit=-1;$localC2EndCount=0;$sleepStatus='NOT_TESTED';$sleepCycles=0;$pmBaseline=$null
$wantD=[bool]($NativeDecoder -or $NativeEncoder -or $PublicDecoder)
$planMode='S';if($Airbrush){$planMode+='A'};if($wantD){$planMode+='D'};if($NativeEncoder){$planMode+='E'};if($PublicDecoder){$planMode+='P'}
$initialStability='NOT_TESTED';$encoderStatus='NOT_TESTED';$encoderResult=$null;$nativeResult=$null;$script:R15ServiceLog=$null;$script:R15AppLog=$null;$start=-1.0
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
 Need ((S 'uname -r' 'kernel') -ceq $release.kernel_release) 'Wrong running R16 kernel'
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
 Need ((S 'getprop ro.product.vendor.device' 'board') -ceq 'flame' -and (S 'getprop ro.hardware' 'actual-init-hardware') -ceq 'sm8150') 'Wrong board or hardware init path'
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
 Need ($null -ne $live -and $live.Host.Alive) 'Continuous gate evidence unavailable'
 $d=S 'dmesg' 'gate-dmesg' 12
 $gt=[FlameR13JointHost.Job]::ReadText($live.Out)
 $gateRows=@(Get-R16KernelRows ($gt+"`n"+$d) $start | Where-Object{$_.Message -cmatch '^flame-venus-gate:'})
 Need (@($gateRows|Where-Object{$_.Message -cmatch 'GFAIL_STOP'}).Count -eq 0 -and @($gateRows|Where-Object{$_.Message -cmatch 'GREADY'}).Count -eq 1) 'Missing/duplicate current GREADY or failure stop'
 Need (@($gateRows|Where-Object{$_.Message -cmatch 'NS fwspec=0x00602300'}).Count -eq 1) 'Exact current NS fwspec not confirmed'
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
  $starts=@(Get-R16KernelRows $kernelText $start|Where-Object{$_.Message -cmatch '^qcom-venus aa00000\.video-codec: SM8150 HFI4 IRIS1 explicit qtbl='})
  $done=@(Get-R16KernelRows $kernelText $start|Where-Object{$_.Message -cmatch '^qcom-venus aa00000\.video-codec: SM8150 SYS_INIT_DONE acknowledged'})
  Need ($starts.Count -eq 1 -and $done.Count -eq 1) 'Repeated/missing core initialization; no decoder continuation'
  # A later version callback is informational, but if captured must be unique
  # and match the same locked signed firmware image.
  $versions=@(Get-R16KernelRows $kernelText $start|Where-Object{$_.Message -cmatch '^qcom-venus aa00000\.video-codec: SM8150 firmware version '})
  if($versions.Count -gt 0){
   Need ($versions.Count -eq 1 -and $versions[0].Message -cmatch 'qcom-venus aa00000\.video-codec: SM8150 firmware version 14:VIDEO\.IR\.1\.2-00053-PROD-1$') 'Unexpected firmware version property'
  }
 }

 $alerts=@()
 foreach($line in ($kernelText -split '\r?\n')){
  $t=[regex]::Match($line,'^\s*(?:<\d+>)?\[\s*(\d+\.\d+)\]')
  if($t.Success -and [double]::Parse($t.Groups[1].Value,[Globalization.CultureInfo]::InvariantCulture) -gt $start -and $line -match 'PM:.*(?:dpm_run_callback\(\):.*returns -[0-9]+|failed to (?:suspend|resume): error -[0-9]+)|error:.*(?:suspend|resume).*failed|Flame SEE sleepstate (?:clear|set) failed:|\bPM: suspend (?:entry\s*\(|exit\b)'){$alerts+=$line;continue}
  if($t.Success -and [double]::Parse($t.Groups[1].Value,[Globalization.CultureInfo]::InvariantCulture) -ge $start -and
    $line -match '(?i)kernel panic|watchdog.{0,80}(bite|fatal)|remoteproc.{0,100}(?:crash(?:ed| detected)|fatal|recover(?:ing|ed|y started)|subsystem restart)|(?:slpi|sdsp|5c00000\.remoteproc).{0,100}(?:crash(?:ed| detected)|fatal|forcing SLPI SSR|recover(?:ing|ed|y started))|arm-smmu.{0,80}fault|iommu.{0,80}fault|flame-venus-gate:.{0,80}GFAIL_STOP|venus.{0,120}(fatal|sys.?error|session.?error|timed? ?out|timeout|FAILED_(QUARANTINED|STOPPED)|PAS.{0,40}fail|firmware.{0,40}fail|HFI.{0,40}fail)|video-codec.{0,120}(fatal|session.?error|sys.?error|timeout|failed)|avc:.{0,200}denied.{0,200}(venus|video[0-9]+|video_device|video-codec)|qcom-venus aa00000\.video-codec: SM8150 (?:(?:decoder|encoder) release (?:failed\b|status=(?:-[0-9]+|[1-9][0-9]*)(?:\s|$)|outcome=(?!END status=0$).*)|HFI session wait failed\b|actual PAS stop ret=|PAS stop failed\b|retaining [0-9]+ MMAP buffers\b|source event invalid\b|unsupported sequence property\b|malformed sequence event\b|unknown actual source event\b|unexpected second source event\b)'){
    if($fallbackExempt -cnotcontains $line){$alerts+=$line}
  }
 }
 $alerts|Set-Content -LiteralPath (Join-Path $run ("alerts-"+$Label+".txt"))
 Need ($alerts.Count -eq 0) "New serious kernel alert before/at $Label; stop now"
}
function Get-R16KernelRows([string]$Text,[double]$After){
 $seen=[Collections.Generic.HashSet[string]]::new([StringComparer]::Ordinal)
 foreach($line in ($Text -split '\r?\n')){
  $m=[regex]::Match($line,'^\s*(?:<\d+>)?\[\s*(\d+\.\d+)\]\s+(.*)$')
  if(!$m.Success){continue}
  $stamp=[decimal]::Parse($m.Groups[1].Value,[Globalization.CultureInfo]::InvariantCulture)
  $msg=$m.Groups[2].Value
  if([double]$stamp -le $After){continue}
  $key=$stamp.ToString('0.############################',[Globalization.CultureInfo]::InvariantCulture)+'|'+$msg
  if($seen.Add($key)){[pscustomobject]@{Stamp=[double]$stamp;Message=$msg;Text=$line;Key=$key}}
 }
}
function Native-EndRows([string]$Text,[double]$At){
 return @(Get-R16KernelRows $Text $At | Where-Object{$_.Message -ceq 'qcom-venus aa00000.video-codec: SM8150 decoder release outcome=END status=0'} | ForEach-Object{$_.Text})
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
 # CreateNew wins across Windows processes using the same R16 folder.
 # If creation or close is uncertain never overwrite/remove the old marker.
 $f=[IO.File]::Open($MarkerPath,[IO.FileMode]::CreateNew,[IO.FileAccess]::Write,[IO.FileShare]::None)
 $f.Dispose()
}
function Build-GateDispatchCommand([string]$Boot,[string]$SystemPid,[long]$SystemStart,[string]$AttemptDir,[string]$StageDir,[string]$GateSha){
 Need ($Boot -cmatch '^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$' -and $SystemPid -cmatch '^[1-9][0-9]{0,9}$' -and $SystemStart -gt 0) 'Invalid gate dispatch identity'
 Need ($AttemptDir -ceq "/data/local/tmp/flame-venus-r16-$Boot" -and $StageDir -cmatch ('^/data/local/tmp/flame-venus-r16-stage-'+$Boot+'-[0-9a-f]{32}$')) 'Gate directories mismatch boot identity'
 Need ($GateSha -cmatch '^[a-f0-9]{64}$') 'Gate SHA absent'
 # Repeat actual framework awake/lock and identity in the same sole adb shell
 # that atomically claims the legacy per-boot remote marker and calls insmod.
 # No double quotes in the remote command (host process transport forbids them).
 # grep/sort + unquoted word splitting intentionally reject missing or conflicting
 # values (POSIX test sees too many arguments and exits nonzero).
 $wake='test x$(dumpsys power | grep -E ''^[[:space:]]*mWakefulness(Raw)?=(Awake|Asleep|Dozing|Dreaming)[[:space:]]*$'' | sed ''s/.*=//'' | sort -u) = xAwake'
 $changing='test x$(dumpsys power | grep -E ''^[[:space:]]*mWakefulnessChanging=(true|false)[[:space:]]*$'' | sed ''s/.*=//'' | sort -u) = xfalse'
 $lock='test x$(dumpsys window policy | grep -E ''^[[:space:]]*inputRestricted=(true|false)[[:space:]]*$'' | sed ''s/.*=//'' | sort -u) = xfalse'
 $steps=@(('test x$(cat /proc/sys/kernel/random/boot_id) = x'+$Boot),('test x$(pidof system_server) = x'+$SystemPid),('test x$(awk ''{print $22}'' /proc/'+$SystemPid+'/stat) = x'+$SystemStart), 'test x$(getenforce) = xEnforcing', 'test x$(id -u) = x0', 'test x$(getprop ro.product.vendor.device) = xflame', 'test x$(getprop sys.boot_completed) = x1', 'test x$(getprop ro.hardware) = xsm8150','(test x$(getprop ro.boot.slot_suffix) = x_b || test x$(getprop ro.boot.slot_suffix) = xb)','test x$(uname -r) = x6.18.39-4k-g3dd93d5f1d92-dirty-f25-r16-late-joint','test x$(sha256sum /sys/kernel/notes | awk ''{print $1}'') = x0e1480586e0aa33ab4d4fec463172415d7435db7dc71b24378adf62f1ef9f645','test x$(getprop vendor.flame.venus.public.enable) = x0','test x$(getprop vendor.flame.venus.public.decision) = xpending', 'test x$(cat /proc/sys/kernel/modules_disabled) = x0', 'test x$(tr -d ''\000'' < /proc/device-tree/soc@0/video-codec@aa00000/status) = xdisabled', $wake,$changing,$lock, 'test ! -e /sys/bus/platform/devices/aa00000.video-codec && test ! -L /sys/bus/platform/devices/aa00000.video-codec && test ! -d /sys/bus/platform/drivers/qcom-venus && test ! -d /sys/module/flame_venus_gate && test ! -d /sys/module/venus_core && test ! -d /sys/module/venus_dec && test ! -d /sys/module/venus_enc', 'test -r /proc/modules && ! grep -E ''^(flame_venus_gate|venus_core|venus_dec|venus_enc) '' /proc/modules', ('test x$(stat -c %u:%a '+$StageDir+') = x0:700'), ('test x$(sha256sum '+$StageDir+'/flame_venus_gate.ko | awk ''{print $1}'') = x'+$GateSha), ('test x$(stat -c %u:%a '+$StageDir+'/flame_venus_gate.ko) = x0:400'),('test x$(cat /proc/sys/kernel/random/boot_id) = x'+$Boot),('test x$(pidof system_server) = x'+$SystemPid),('test x$(awk ''{print $22}'' /proc/'+$SystemPid+'/stat) = x'+$SystemStart),'umask 077',("mkdir $AttemptDir"), 'echo R16_GATE_REMOTE_CLAIMED',("insmod $StageDir/flame_venus_gate.ko enumerate=1"),'echo R16_GATE_INSMOD_RETURNED')
 return $steps -join ' && '
}
function Gate-DispatchOutcome($Result){
 # Receipt text isn't GREADY. Success still requires actual hardware logs.
 $lines=@($Result.Text -split '\r?\n'|Where-Object{$_})
 $claim=@($lines|Where-Object{$_ -ceq 'R16_GATE_REMOTE_CLAIMED'}).Count
 $returned=@($lines|Where-Object{$_ -ceq 'R16_GATE_INSMOD_RETURNED'}).Count
 if($Result.Code -eq 0 -and $Result.DrainComplete -and $lines.Count -eq 2 -and $lines[0] -ceq 'R16_GATE_REMOTE_CLAIMED' -and $lines[1] -ceq 'R16_GATE_INSMOD_RETURNED'){return 'INSMOD_RETURNED_UNVERIFIED'}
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
function Assert-LoadedModules([string[]]$Late=@()){
 $rows=@((S 'cat /proc/modules' 'matched-module-inventory') -split '\r?\n'|Where-Object{$_})
 $allowed=@('boot_watch','flamelog','i2c_qcom_geni','max1720x_battery','pm8941_pwrkey','qcom_tsens','rtc_pm8xxx','ftm5')+@($Late)
 $names=@()
 foreach($row in $rows){
  Need ($row -cmatch '^([A-Za-z0-9_]+)\s+[0-9]+\s+[0-9]+\s+\S+\s+Live\s+\S+(?:\s+.*)?$') 'Unexpected module inventory or non-live module state'
  $name=$Matches[1];Need ($allowed -ccontains $name -and $names -cnotcontains $name) "Unexpected or duplicate loaded module: $name"
  $names+=@($name)
 }
 foreach($name in $Late){Need ($names -ccontains $name) "Required matched late module absent: $name"}
 Need (@($names|Where-Object{$allowed -cnotcontains $_}).Count -eq 0) 'Unexpected vendor legacy module'
}
function Build-R16ModuleCommand([ValidateSet('core','decoder','encoder')][string]$Which,[string]$Sha,[bool]$Encoder,[bool]$Public){
 Need ($boot -cmatch '^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$' -and $systemPid -cmatch '^[1-9][0-9]{0,9}$' -and $systemStart -gt 0 -and $stageRemote -cmatch ('^/data/local/tmp/flame-venus-r16-stage-'+$boot+'-[0-9a-f]{32}$') -and $remote -ceq "/data/local/tmp/flame-venus-r16-$boot" -and $Sha -cmatch '^[a-f0-9]{64}$') 'Invalid matched late module dispatch'
 $wake='test x$(dumpsys power | grep -E ''^[[:space:]]*mWakefulness(Raw)?=(Awake|Asleep|Dozing|Dreaming)[[:space:]]*$'' | sed ''s/.*=//'' | sort -u) = xAwake'
 $changing='test x$(dumpsys power | grep -E ''^[[:space:]]*mWakefulnessChanging=(true|false)[[:space:]]*$'' | sed ''s/.*=//'' | sort -u) = xfalse'
 $lock='test x$(dumpsys window policy | grep -E ''^[[:space:]]*inputRestricted=(true|false)[[:space:]]*$'' | sed ''s/.*=//'' | sort -u) = xfalse'
 $identity=@(('test x$(cat /proc/sys/kernel/random/boot_id) = x'+$boot),('test x$(pidof system_server) = x'+$systemPid),('test x$(awk ''{print $22}'' /proc/'+$systemPid+'/stat) = x'+$systemStart))
 $steps=$identity+@('test x$(id -u) = x0','test x$(getenforce) = xEnforcing','test x$(getprop ro.product.vendor.device) = xflame','test x$(getprop ro.hardware) = xsm8150','(test x$(getprop ro.boot.slot_suffix) = x_b || test x$(getprop ro.boot.slot_suffix) = xb)','test x$(getprop sys.boot_completed) = x1','test x$(uname -r) = x6.18.39-4k-g3dd93d5f1d92-dirty-f25-r16-late-joint','test x$(sha256sum /sys/kernel/notes | awk ''{print $1}'') = x0e1480586e0aa33ab4d4fec463172415d7435db7dc71b24378adf62f1ef9f645','test x$(getprop vendor.flame.venus.public.enable) = x0','test x$(getprop vendor.flame.venus.public.decision) = xpending','test x$(cat /proc/sys/kernel/modules_disabled) = x0','test x$(cat /sys/module/flame_venus_gate/parameters/result) = xGREADY',('test x$(stat -c %u:%a '+$stageRemote+') = x0:700'),('test x$(stat -c %u:%a '+$remote+') = x0:700'),$wake,$changing,$lock)
 if($Which -ceq 'core'){
  $file='venus-core.ko';$enc=if($Encoder){1}else{0};$args2="flame_sm8150_decode=1 flame_sm8150_qtbl=456 flame_sm8150_encode=$enc"
  $steps+=@('test ! -L /sys/bus/platform/devices/aa00000.video-codec/driver','test ! -d /sys/module/venus_core && test ! -d /sys/module/venus_dec && test ! -d /sys/module/venus_enc')
 }elseif($Which -ceq 'decoder'){
  $file='venus-dec.ko';$pub=if($Public){1}else{0};$args2="flame_android_c2=$pub"
  $steps+=@('test -d /sys/module/venus_core && test ! -d /sys/module/venus_dec && test ! -d /sys/module/venus_enc')
 }else{
  $file='venus-enc.ko';$args2='flame_native_encode=1'
  $steps+=@('test -d /sys/module/venus_core && test -d /sys/module/venus_dec && test ! -d /sys/module/venus_enc','test x$(cat /sys/module/venus_core/parameters/flame_sm8150_encode) = xY')
 }
 $steps+=@(('test x$(stat -c %u:%a '+$stageRemote+'/'+$file+') = x0:400'),('test x$(sha256sum '+$stageRemote+'/'+$file+' | awk ''{print $1}'') = x'+$Sha))
 return ($steps+$identity+@("insmod $stageRemote/$file $args2")) -join ' && '
}
function Get-R16PhysicalNode([ValidateSet('decoder','encoder')][string]$Kind){
 $inv=S 'for n in /sys/class/video4linux/video*; do [ -r $n/name ] || continue; echo ${n##*/}:$(cat $n/name):$(readlink -f $n/device); done' ('physical-'+$Kind)
 $nodes=@()
 foreach($line in ($inv -split '\r?\n')){
  if($line -cmatch ('^(video[0-9]{1,3}):qcom-venus-'+$Kind+':.*/aa00000\.video-codec(?:/.*)?$')){$nodes+=('/dev/'+$Matches[1])}
 }
 Need ($nodes.Count -eq 1) "Expected exactly one actual Venus $Kind"
 return $nodes[0]
}
function Assert-PublicInert {
 Same-Boot
 Need ((Get-R15PublicProp 'enable') -ceq '0' -and (Get-R15PublicProp 'decision') -ceq 'pending') 'Public service already enabled; no concurrent native qualification'
}
function Get-R16PassiveStatus {
 Assert-PublicInert
 $id=Get-R15HidlPid
 $p=Get-R15PublicProcess $id 'service'
 Test-R15LiveStoreDump (S 'lshal debug android.hardware.media.c2@1.0::IComponentStore/flame_venus' 'r16-passive-live-traits' 15)
 Same-Boot;Assert-PublicInert
 Need ((Get-R15HidlPid) -ceq $id) 'Passive service PID changed'
 $p2=Get-R15PublicProcess $id 'service'
 Need ($p.Token -ceq $p2.Token) 'Passive service epoch changed'
 return $p
}
function Run-R16Airbrush {
 $py=Get-Command py.exe -CommandType Application -ErrorAction Stop
 $file=Join-Path $root 'Check-R16-Airbrush.py'
 $epoch="$boot/$systemPid/$systemStart"
 Request-R16SensorStage $sg 'before-airbrush'
 Healthy;No-Early;Need-Awake 'R16 Airbrush';Check-Alerts 'before-airbrush';Assert-PublicInert
 $args2=(@('-3',$file,'--serial',$Serial,'--identify','--reviewed-cold','--expected-epoch',$epoch,'--guard-status',(Join-Path $sg.Dir 'guard-status.json'))|ForEach-Object{Quote-ProcessArg $_}) -join ' '
 $out=Join-Path $run 'airbrush-identify.json';$err=Join-Path $run 'airbrush-identify.err'
 $j=[FlameR13JointHost.Job]::new($py.Source,$args2,$out,$err)
 try{
  $watch=[Diagnostics.Stopwatch]::StartNew();$monitorError=$null;$next=5000
  while($j.Alive -and $watch.ElapsedMilliseconds -lt 170000){
   Start-Sleep -Milliseconds 500
   if($j.Alive -and $watch.ElapsedMilliseconds -ge $next){
    $next=$watch.ElapsedMilliseconds+5000
    try{
     Need ($sg.Job.Alive) 'Airbrush live sensor guard lost'
     $gstate=Read-GuardJson (Join-Path $sg.Dir 'guard-status.json')
     Need ($null -ne $gstate -and $gstate.state -ceq 'READY') 'Airbrush live sensor guard STOP/unknown'
     Same-Boot;Healthy;Need-Awake 'Airbrush live';Check-Alerts 'Airbrush live'
    }catch{
     $monitorError=$_.Exception.Message
     # Publish cancellation immediately so Python's final pre-dispatch guard
     # cannot use an otherwise still-READY heartbeat after parent PM failure.
     try{
      $cancel=Join-Path $sg.Dir 'guard-cancel.json'
      if(!(Test-Path -LiteralPath $cancel)){New-GuardMarker $cancel @{cancelled=$true}}
     }catch{Step 'Airbrush guard-cancel publication uncertain; await native cleanup, no Venus.'}
     break
    }
   }
  }
  $remaining=[Math]::Max(0,[int](180000-$watch.ElapsedMilliseconds))
  $r=$j.End($remaining,$false)
  Need ($null -eq $monitorError) "Airbrush live health changed: $monitorError; STOP before Venus."
  Need ($r.Code -eq 0 -and $r.NaturalExit -and $r.DrainComplete) 'Airbrush refused, failed or uncertain. STOP before ANY Venus action; do not retry.'
  $st=[FlameR13JointHost.Job]::ReadText($out)|ConvertFrom-Json
  Need ($st.new_hardware_test -eq $true -and $st.post_owner -ceq 'absent' -and $st.actual_identity_result -cmatch '^pmic-revision-observed 0x[0-9a-f]{2} and cold-restored$' -and $st.venussafety -ceq 'actual PMIC ID cold-restored; client destroyed; kernel gate still rechecks') 'Airbrush ID/clean restore not qualified. STOP before any Venus action'
 }finally{try{[void]$j.End(0,$true)}catch{}}
 Same-Boot;Healthy;No-Early;Need-Awake 'after-airbrush';Check-Alerts 'after-airbrush'
 Request-R16SensorStage $sg 'after-airbrush'
 return $st.actual_identity_result
}
function Save-Summary([string]$Status,[string]$Reason){
 [ordered]@{status=$Status;reason=$Reason;scope='awake R16 exact matched kit, no physical sleep claimed';stage=$stage;requested_plan=$planMode;boot_id=$boot;system_server_pid=$systemPid;system_server_start_ticks=$systemStart;kernel_release=$release.kernel_release;candidate_lock_sha256=$candidatePin;initial_stability=$initialStability;sensor_stability=$sensorStatus;sensor_sleep='NOT_TESTED';airbrush=$airbrushStatus;native_decoder=$nativeStatus;native_decoder_result=$nativeResult;native_encoder=$encoderStatus;native_encoder_result=$encoderResult;public_decoder=$publicStatus;public_end_count=$publicEndCount;camera='NOT_TESTED_R15_CAMERA_RETAINED';native_end_count=$nativeEndCount;host_marker_state=$hostMarkerState;gate_dispatch_state=$gateDispatchState;stage_only_state=$stageState;stage_only_dir=$stageRemote;attempted=$attempted;default_codec_selection='UNCHANGED';automatic_boot='NOT_ENABLED'}|ConvertTo-Json -Depth 8|Set-Content -LiteralPath (Join-Path $run 'summary.json') -Encoding UTF8
}
try{
 $guards+=@(Get-KitGuards $release)
 $lockPath=Join-Path $root 'candidate-lock.json';$len=(Get-Item -LiteralPath $lockPath).Length
 Need ($len -gt 100 -and $len -lt 16384) 'Bad R16 candidate lock size'
 $lg=Open-ExactFile $lockPath $candidatePin $len;$guards+=[pscustomobject]@{Stream=$lg;Path=$lockPath;Hash=$candidatePin}
 $rd=[IO.StreamReader]::new($lg,[Text.Encoding]::UTF8,$true,4096,$true);try{$m=$rd.ReadToEnd()|ConvertFrom-Json}finally{$rd.Dispose()}
 Assert-Fields $m @('schema','reviewed','kernel_release','dt_mode','profile','files','vendor_payloads')
 Need ($m.schema -eq 1 -and $m.reviewed -eq $true -and $m.kernel_release -ceq $release.kernel_release -and $m.dt_mode -ceq 'late-template-direct-disabled' -and [string]$m.profile -ceq '456') 'Wrong R16 candidate lock'
 $paths=@('modules/flame_venus_gate.ko','modules/venus-core.ko','modules/venus-dec.ko','modules/venus-enc.ko','Venus/venus-firmware.sha256','Venus/venus_probe','Venus/fixture.h264','Venus/flame_native_encode_probe','Venus/verify_bitstream.py','R16Awake/SensorGuard-R16.ps1','R16Awake/SensorIntegration-R16.ps1','R16Awake/NativeDecoder-R16.ps1','R16Awake/NativeEncodeQualification.ps1','R16Awake/PublicProof-R16.ps1','Public/FlamePublicAvcProof.apk','Check-R16-Airbrush.py','r13_evidence_base.py','r16-airbrush-reference.dtb')
 Assert-Fields $m.files $paths
 Need ($m.files.'Venus/venus-firmware.sha256' -ceq '661e6cb6b4ae5b79b32171137ed00e8f7508bd46dc4da96cc4be1a6a947d8c7e') 'Original signed firmware manifest changed'
 foreach($p in $paths){$path=Join-Path $root $p;$sha=[string]$m.files.PSObject.Properties[$p].Value;$g=Open-ExactFile $path $sha (Get-Item -LiteralPath $path).Length;$guards+=[pscustomobject]@{Stream=$g;Path=$path;Hash=$sha}}
 . (Join-Path $root 'R16Awake/PublicProof-R16.ps1')
 . (Join-Path $root 'R16Awake/SensorIntegration-R16.ps1')
 . (Join-Path $root 'R16Awake/NativeDecoder-R16.ps1')
 . (Join-Path $root 'R16Awake/NativeEncodeQualification.ps1')
 if($Airbrush){
  $py=Get-Command py.exe -CommandType Application -ErrorAction Stop
  $po=Join-Path $run 'python-precheck.out';$pe=Join-Path $run 'python-precheck.err'
  $pj=[FlameR13JointHost.Job]::new($py.Source,'-3 --version',$po,$pe)
  try{
   $pr=$pj.End(10000,$false);$ver=([FlameR13JointHost.Job]::ReadText($po)+"`n"+[FlameR13JointHost.Job]::ReadText($pe)).Trim()
   $vm=[regex]::Match($ver,'^Python 3\.([0-9]+)\.[0-9]+(?:[a-z0-9.+-]*)?$')
   Need ($pr.Code -eq 0 -and $pr.NaturalExit -and $pr.DrainComplete -and $vm.Success -and [int]$vm.Groups[1].Value -ge 8) 'Explicit Airbrush requires Python 3.8+ and Windows py launcher before stability window.'
  }finally{try{[void]$pj.End(0,$true)}catch{}}
 }
 Need ((A @('get-state') 'adb-state').Text -ceq 'device') 'ADB offline'
 $boot=S 'cat /proc/sys/kernel/random/boot_id' 'initial-boot'
 Need ($boot -cmatch '^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$') 'Invalid boot ID'
 if($ExpectedBoot){Need ($boot -ceq $ExpectedBoot) 'Boot changed between wrapper and child; stop before physical tests'}
 $systemPid=S 'pidof system_server' 'initial-system-server-pid'
 Need ($systemPid -cmatch '^[1-9][0-9]{0,9}$') 'Invalid system_server PID'
 Need ((S 'id -u' 'initial-uid') -ceq '0') 'Existing adb root required; no adbd restart'
 $systemStart=Current-SystemStart;$canPreserve=$true
 $slot=S 'getprop ro.boot.slot_suffix' 'initial-slot'
 Need (@('_b','b') -ccontains $slot) 'Expected active Android B slot'
 Same-Boot
 Need ((S 'getprop ro.product.vendor.device' 'board') -ceq 'flame' -and (S 'getprop ro.hardware' 'actual-init-hardware') -ceq 'sm8150') 'Wrong board or hardware init path'
 Check-Hash '/sys/kernel/notes' '0e1480586e0aa33ab4d4fec463172415d7435db7dc71b24378adf62f1ef9f645'
 $marker=Join-Path $logRoot ("boot-"+$boot+".gate-attempted");$remote="/data/local/tmp/flame-venus-r16-$boot"
 Need (!(Test-Path -LiteralPath $marker)) 'Gate attempt already recorded; never delete to retry'
 foreach($v in @('r13','r14','r15','r16')){
  $mr="/data/local/tmp/flame-venus-$v-$boot";Need ((A @('shell',"test ! -e $mr && test ! -L $mr") 'no-prior-gate-marker' 8 -Optional).Code -eq 0) 'Old gate marker for current boot; no retry'
 }
 No-Early;Assert-LoadedModules
 $stage='passive-stability'
 Need-Awake 'initial';$script:pmBaseline=Suspend-Counters 'baseline'
 $script:pmBaseline|ConvertTo-Json|Set-Content -LiteralPath (Join-Path $run 'awake-pm-baseline.json') -Encoding UTF8
 $past=S 'dmesg' 'initial-stability-dmesg' 10
 Need ($past -notmatch 'flame-venus-gate:.*(?:G0 explicit|GREADY|GFAIL_STOP)') 'Previous gate activity this boot'
 $start=Kernel-LastStamp $past;Need ($start -ge 0) 'No monotonic printk anchor'
 $live=Start-HostAdb @('shell','dmesg -w | head -n 50000') 'kernel-live';Start-Sleep -Milliseconds 700
 Need ($live.Host.Alive -and (Test-Path -LiteralPath $live.Out) -and (Get-Item -LiteralPath $live.Out).Length -gt 0) 'Live kernel collector unavailable'
 Healthy;Check-Alerts 'initial-stability';Assert-PublicInert
 Step 'R16 first observes 420 seconds of actual awake stability, no new hardware. Keep unlocked; no sleep claim.'
 $sg=Start-R16SensorGuard (Join-Path $root 'R16Awake/SensorGuard-R16.ps1') (Join-Path $run 'sensor-guard') $adb $Serial $release.kernel_release $boot $systemPid $systemStart $planMode 420
 $sensorStatus='UNPROVEN_OR_FAILED'
 # Concurrently verify vendor bytes while the continuous guard gathers real samples.
 $vendorPaths=@($m.vendor_payloads.PSObject.Properties.Name);Need ($vendorPaths.Count -gt 0 -and $vendorPaths.Count -le 64) 'Invalid vendor payload list'
 foreach($vp in $vendorPaths){
  Need ($vp -cmatch '^/vendor/[A-Za-z0-9_./@-]+$' -and $vp -notmatch '\.\.') 'Bad vendor lock path'
  $vh=[string]$m.vendor_payloads.PSObject.Properties[$vp].Value;Need ($vh -cmatch '^[0-9a-f]{64}$') 'Bad vendor hash';Check-Hash $vp $vh
 }
 Check-Hash '/vendor/lib64/libflame_chre_sdsp.so' 'e08dcf7bae7e41f74cda44e74c82e13460092bb4c908b723bebc2bf0dbea89d9'
 $firmware=Get-Content -LiteralPath (Join-Path $root 'Venus/venus-firmware.sha256');Need (@($firmware).Count -eq 6) 'Signed firmware manifest incomplete'
 foreach($line in $firmware){Need ($line -cmatch '^([a-f0-9]{64})  (venus\.(?:mdt|b0[0-4]))$') 'Bad signed firmware row';$sha=$Matches[1];$name=$Matches[2];Check-Hash "/vendor/firmware/$name" $sha}
 $wait=[Diagnostics.Stopwatch]::StartNew();$next=0.0;$ready=$false
 while($wait.Elapsed.TotalSeconds -lt 510){
  Need ($sg.Job.Alive) 'Sensor guard exited before stability'
  $st=Read-GuardJson (Join-Path $sg.Dir 'guard-status.json')
  if($null -ne $st){
   Need ($st.state -cne 'STOP') ("Sensor stability STOP: "+$st.reason)
   if($st.state -ceq 'READY'){Assert-GuardState $sg $st 'READY';$ready=$true;break}
   Need ($st.state -ceq 'OBSERVING') 'Unexpected stability state'
  }
  if($wait.Elapsed.TotalSeconds -ge $next){
   Healthy;No-Early;Check-Alerts 'passive-stability';Assert-PublicInert;Assert-LoadedModules
   Step ("Still observing actual awake stability; elapsed wait {0}s (420s guard observation required)." -f [int]$wait.Elapsed.TotalSeconds)
   $next=$wait.Elapsed.TotalSeconds+30
  }
  Start-Sleep -Seconds 2
 }
 Need $ready '420-second stability window not proven'
 Wait-R16SensorReady $sg
 Healthy;No-Early;Check-Alerts 'initial-READY';Assert-PublicInert
 $initialStability='PASS_420S_ACTUAL_AWAKE_WINDOW';Step 'Initial 420-second awake stability observed. Physical tasks only if explicitly selected.'
 if($Airbrush){
  $stage='airbrush';$airbrushStatus='REQUESTED_NOT_PROVEN'
  $airbrushStatus=Run-R16Airbrush
  Step ("Airbrush result: "+$airbrushStatus+"; accelerator/Face Unlock remain unproven.")
 }
 # No passive metadata assertion is a runtime hardware proof.
 if($wantD){
  $stage='passive-codec2'
  $p=Get-R16PassiveStatus
  $publicStatus='STATIC_NARROW_REGISTERED_HISTORICAL_ONLY'
  if($PublicDecoder){$publicState=Initialize-R15Public;Need ($publicState.Process.Token -ceq $p.Token) 'Public service changed between live proofs'}
 }
 if($wantD){
  $stage='stage-only';Healthy;No-Early;Assert-PublicInert
  $stageRemote="/data/local/tmp/flame-venus-r16-stage-$boot-"+[guid]::NewGuid().ToString('N')
  $stageState='CREATE_REQUESTED';[void](A @('shell',"umask 077; mkdir $stageRemote") 'create-stage-only-dir' 8);$stageState='CREATED'
  $moduleNames=@('flame_venus_gate.ko','venus-core.ko','venus-dec.ko');if($NativeEncoder){$moduleNames+=@('venus-enc.ko')}
  foreach($name in $moduleNames){
   $local=Join-Path $root ("modules/"+$name);$sha=[string]$m.files.PSObject.Properties["modules/$name"].Value
   [void](A @('push',$local,"$stageRemote/$name") 'stage-matched-module' 20);[void](S "chmod 400 $stageRemote/$name" 'read-only-module');Check-Hash "$stageRemote/$name" $sha
  }
  $stageState='HASH_VERIFIED'
  Healthy;No-Early;Need-Awake 'before-gate';Check-Alerts 'before-gate';Assert-LoadedModules;Assert-PublicInert
  Need (!(Test-Path -LiteralPath $marker) -and (A @('shell',"test ! -e $remote && test ! -L $remote") 'no-final-marker' 8 -Optional).Code -eq 0) 'Prior gate attempt'
  Request-R16SensorStage $sg 'before-gate'
  $stage='enumerate';$gateCommand=Build-GateDispatchCommand $boot $systemPid $systemStart $remote $stageRemote ([string]$m.files.'modules/flame_venus_gate.ko')
  Need-Awake 'dispatch-gate';$hostMarkerState='CLAIM_REQUESTED';Claim-HostAttempt $marker;$hostMarkerState='COMMITTED';$attempted=$true
  $gateDispatchState='REQUESTED_UNKNOWN';$gateResult=A @('shell',$gateCommand) 'insmod-gate-once' 45 -Optional;$gateDispatchState=Gate-DispatchOutcome $gateResult
  Need ($gateDispatchState -ceq 'INSMOD_RETURNED_UNVERIFIED') 'Gate dispatch uncertain; no retry'
  Gate-Ready $true;Healthy;Check-Alerts 'after-gate';Assert-LoadedModules @('flame_venus_gate')
  $gateDispatchState='GREADY';Request-R16SensorStage $sg 'after-gate'
  $stage='core';$coreStart=Kernel-LastStamp (S 'dmesg' 'before-core-phase-dmesg' 10)
  Need ($coreStart -ge $start -and $live.Host.Alive) 'Core attempt anchor unavailable'
  Need-Awake 'dispatch-core';Assert-PublicInert
  [void](A @('shell',(Build-R16ModuleCommand 'core' ([string]$m.files.'modules/venus-core.ko') ([bool]$NativeEncoder) ([bool]$PublicDecoder))) 'insmod-core-once' 60)
  Same-Boot
  Need ((S 'cat /sys/bus/platform/devices/aa00000.video-codec/flame_status' 'hfi-status') -ceq 'HFI_READY_UNVERIFIED_FRAME profile=456') 'HFI not ready'
  Need ((S 'readlink -f /sys/bus/platform/devices/aa00000.video-codec/driver' 'driver') -match '/qcom-venus$') 'Physical driver not bound'
  $encOpt=if($NativeEncoder){'Y'}else{'N'}
  Need ((S 'cat /sys/module/venus_core/parameters/flame_sm8150_decode' 'decode-optin') -ceq 'Y' -and (S 'cat /sys/module/venus_core/parameters/flame_sm8150_qtbl' 'profile') -ceq '456' -and (S 'cat /sys/module/venus_core/parameters/flame_sm8150_encode' 'encode-optin') -ceq $encOpt) 'Core parameters mismatch'
  Healthy;Verify-CoreProof;Check-Alerts 'after-core';Assert-LoadedModules @('flame_venus_gate','venus_core');Request-R16SensorStage $sg 'after-core'
  $stage='decoder';Need-Awake 'dispatch-decoder';Assert-PublicInert
  [void](A @('shell',(Build-R16ModuleCommand 'decoder' ([string]$m.files.'modules/venus-dec.ko') ([bool]$NativeEncoder) ([bool]$PublicDecoder))) 'insmod-decoder-once' 35)
  Gate-Ready $false;Healthy
  $pubOpt=if($PublicDecoder){'Y'}else{'N'}
  Need ((S 'cat /sys/module/venus_dec/parameters/flame_android_c2' 'android-c2-immutable') -ceq $pubOpt) 'Wrong immutable decoder policy'
  Assert-LoadedModules @('flame_venus_gate','venus_core','venus_dec')
  $node=Get-R16PhysicalNode 'decoder';Check-Alerts 'after-decoder';Request-R16SensorStage $sg 'after-decoder'
  $stage='native-decoder';$nativeStatus='REQUESTED_NOT_PROVEN'
  $nativeResult=Invoke-R16NativeDecoder (Join-Path $root 'Venus/venus_probe') (Join-Path $root 'Venus/fixture.h264') $stageRemote $node ([bool]$PublicDecoder)
  Need ($nativeResult.status -ceq 'PASS_NATIVE_R16_AVC_24' -and $nativeResult.actual_end_count -eq 1) 'Fresh R16 native decoder proof failed'
  $nativeStatus=$nativeResult.status;$nativeEndCount=1
  if($NativeEncoder){
   $stage='native-encoder'
   Need ($null -ne $sg.ActualMask) 'Encoder admission was not independently bound'
   $mask=Get-R16EncoderMask (S 'cat /sys/bus/platform/devices/aa00000.video-codec/flame_encoder_fw' 'r16-final-encode-mask')
   Need ($mask.Raw -eq $sg.ActualMask.Raw -and $mask.Admitted -eq $sg.ActualMask.Admitted) 'Encoder mask changed'
   if($mask.Admitted -eq 0){$encoderStatus='NOT_ADMITTED_BY_ACTUAL_FIRMWARE';Step 'Actual firmware admitted no AVC/HEVC encoder; no encoder module loaded.'}
   else{
    $encoderStatus='REQUESTED_NOT_PROVEN'
    Healthy;Assert-PublicInert;Request-R16SensorStage $sg 'before-encoder-load'
    [void](A @('shell',(Build-R16ModuleCommand 'encoder' ([string]$m.files.'modules/venus-enc.ko') $true ([bool]$PublicDecoder))) 'insmod-encoder-once' 35)
    Healthy;Check-Alerts 'after-encoder-load';Assert-LoadedModules @('flame_venus_gate','venus_core','venus_dec','venus_enc')
    Need ((S 'cat /sys/module/venus_enc/parameters/flame_native_encode' 'encoder-root-only-optin') -ceq 'Y') 'Native encoder opt-in absent'
    $encNode=Get-R16PhysicalNode 'encoder';Request-R16SensorStage $sg 'after-encoder-load'
    $encoderResult=Invoke-R16NativeEncode -ProbePath (Join-Path $root 'Venus/flame_native_encode_probe') -ProbeSHA ([string]$m.files.'Venus/flame_native_encode_probe') -RemoteStage $stageRemote -ExpectedBoot $boot -ExpectedNode $encNode -ExpectedSystemPid $systemPid -ExpectedSystemStart $systemStart -RequestFreshSensorStage {param($label) Request-R16SensorStage $sg $label}
    Need ($encoderResult.status -ceq 'COLLECTED_NATIVE_EVIDENCE_NOT_PUBLIC_C2' -and @($encoderResult.results).Count -gt 0) 'Actual native encoder evidence absent'
    $encoderStatus='NATIVE_AU_AND_END_COLLECTED_INDEPENDENT_BITSTREAM_VERIFICATION_PENDING'
   }
  }
  if($PublicDecoder){
   $stage='public-decoder';Healthy;Assert-PublicInert;Assert-R15PublicService $publicState
   Request-R16SensorStage $sg 'before-public-enable'
   $publicOptin=$true;$publicStatus='REQUESTED_NOT_PROVEN'
   $publicResult=Invoke-R15Public $publicState ($node.Substring(5))
   Need ($null -ne $publicResult -and $publicResult.end_count -eq 1 -and $publicResult.anchor -ge $nativeResult.anchor) 'Actual ordinary app proof or distinct firmware END absent'
   $publicEndCount=[int]$publicResult.end_count;$publicStatus='PASS_EXPLICIT_PUBLIC_AVC_24'
   Request-R16SensorStage $sg 'after-public-app';Healthy;Check-Alerts 'after-public-app'
  }else{Assert-PublicInert}
 }
 $stage='final-stability'
 Complete-R16SensorGuard $sg;$sgDone=$true;$sensorStatus='PASS_AWAKE_OBSERVED_WINDOW_AND_SELECTED_STAGES'
 Healthy;Check-Alerts 'final-stability'
 if($PublicDecoder){Assert-R15PublicService $publicState -RequireReady}else{Assert-PublicInert}
 $lastSnapshot=S 'dmesg' 'final-dmesg' 10;Same-Boot
 $liveFile=$live.Out;$liveWasAlive=$live.Host.Alive;$liveEnd=$live.Host.End(0,$true)
 Need ($liveWasAlive -and !$liveEnd.NaturalExit -and $liveEnd.DrainComplete -and $liveEnd.Exited) 'Live kernel final drain unproved';$live=$null
 $drainedText=[FlameR13JointHost.Job]::ReadText($liveFile);Need (@($drainedText -split '\r?\n').Count -lt 50000) 'Kernel log cap'
 Scan-KernelText ($lastKernelText+"`n"+$lastSnapshot+"`n"+$drainedText) 'final-drained'
 if($wantD){
  $ends=@(Native-EndRows $lastKernelText ([double]$nativeResult.anchor));$want=1+$(if($PublicDecoder){1}else{0})
  Need ($ends.Count -eq $want) 'Final actual decoder END count differs from admitted sessions'
  if($PublicDecoder){Need (@(Native-EndRows $lastKernelText ([double]$publicResult.anchor)).Count -eq 1) 'Final separate public END absent/duplicated'}
  $ends|Set-Content -LiteralPath (Join-Path $run 'all-decoder-end-ack.txt') -Encoding UTF8
 }
 if($null -ne $encoderResult){
  $firstEnc=[double](@($encoderResult.results)[0].anchor);Need ($firstEnc -ge $nativeResult.anchor) 'Encoder anchor invalid'
  $ends=@(Get-R16KernelRows $lastKernelText $firstEnc|Where-Object{$_.Message -ceq 'qcom-venus aa00000.video-codec: SM8150 encoder release outcome=END status=0'})
  Need ($ends.Count -eq @($encoderResult.results).Count) 'Final encoder END count differs from actual accepted tuple count'
 }
 $stage='done';Save-Summary 'COMPLETED_SELECTED_STAGES' '';$finished=$true
}catch{
 Step ("STOP at "+$stage+": "+$_.Exception.Message)
 if($publicOptin){try{Same-Boot;[void](S 'setprop vendor.flame.venus.public.enable 0' 'withdraw-unproven-public-optin');Need ((S 'getprop vendor.flame.venus.public.enable' 'withdraw-readback') -ceq '0') 'Withdrawal unverified';Step 'Only future public opens withdrawn; no reset.'}catch{Step 'Opt-in withdrawal unverified; no retry.'}}
 if($canPreserve){try{Preserve}catch{Step 'Device unavailable; PC live dmesg retained.'}}
 Save-Summary 'STOP' $_.Exception.Message
}finally{
 if(!$sgDone -and $null -ne $sg){Cancel-R16SensorGuard $sg}
 Stop-Host $script:R15AppLog;Stop-Host $script:R15ServiceLog;Stop-Host $live
 foreach($g in $guards){try{$g.Stream.Dispose()}catch{}}
 Step "Local evidence: $run. Markers/modules retained; no unload, reset, retry, flash or reboot."
 Write-EvidenceZip
}
if(!$finished){exit 1}
exit 0
