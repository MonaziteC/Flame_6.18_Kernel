#requires -Version 5.1
# UNFINALIZED source template: R12 joint-only run. Exact signed firmware and actual release gates.
# Historical soft restart may already have occurred; current desktop and DSPs must be stable.
# No flash/fastboot, global C2 registration/opt-in, reboot, reset, unbind or reload.
[CmdletBinding()]
param(
 [Parameter(Mandatory=$true)][ValidatePattern('^[A-Za-z0-9][A-Za-z0-9_.:-]*$')][string]$Serial,
 [ValidateSet('Joint')][string]$Mode='Joint',
 [Parameter(Mandatory=$true)][switch]$Reviewed,
 [switch]$ProcessedCamera,
 [switch]$AllowSleepUnproven
)
$ErrorActionPreference='Stop'
$root=$PSScriptRoot
$logRoot=Join-Path $root 'VenusLogs';[void](New-Item -ItemType Directory -Force -Path $logRoot)
$run=Join-Path $logRoot ('R12-Venus-'+$Mode+'-'+(Get-Date -Format 'yyyyMMdd-HHmmss')+'-'+[guid]::NewGuid().ToString('N').Substring(0,6))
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
 if($ProcessedCamera -and $Mode -cne 'Joint'){throw 'ProcessedCamera is optional only in Joint mode.'}
 # Root final integrator must replace both placeholders. No unreviewed locks.
 $commonPin='__R12_COMMON_SHA256__'
 $candidatePin='__R12_CANDIDATE_SHA256__'
 if($commonPin -cnotmatch '^[0-9a-f]{64}$' -or $candidatePin -cnotmatch '^[0-9a-f]{64}$'){throw 'UNFINALIZED R12 source template. STOP before any ADB operation.'}
 $common=Join-Path $PSScriptRoot 'Common.ps1'
 if((Get-FileHash -LiteralPath $common -Algorithm SHA256).Hash.ToLowerInvariant() -cne $commonPin){throw 'Wrong R12 kit Common.ps1; STOP.'}
 . $common
 $release=Get-ReleaseLock
 if($release.kernel_release -cne '6.18.39-4k-g3dd93d5f1d92-dirty-f25-r12-ssc-venus'){throw 'Wrong release version; STOP.'}
 $root=$script:PackageRoot
 $adb=Join-Path (Split-Path -Parent $root) 'adb.exe'
 if(!(Test-Path -LiteralPath $adb -PathType Leaf)){throw 'Place Flame-R12 inside original platform-tools (adb.exe one level above).'}
 Remove-Item Env:ANDROID_SERIAL -ErrorAction SilentlyContinue
}catch{
 [ordered]@{status='STOP';scope=$Mode;stage='local-preflight';reason=$_.Exception.Message;native_status='NOT_TESTED';sensor_stability='NOT_TESTED';sensor_sleep='NOT_TESTED';camera_status='NOT_TESTED';local_codec2='NOT_TESTED';android_codec2='OFF_UNPROVEN'}|ConvertTo-Json|Set-Content -LiteralPath (Join-Path $run 'summary.json') -Encoding UTF8
 Write-Warning ("STOP local preflight: "+$_.Exception.Message)
 Write-EvidenceZip
 exit 1
}
$script:seqNum=0;$live=$null;$guards=@();$boot='';$systemPid='';$slot='';$remote='';$attempted=$false;$finished=$false;$stage='preflight';$systemStart=-1;$canPreserve=$false;$coreStart=-1.0;$fallbackExempt=@();$coreProofVerified=$false;$sg=$null;$sgDone=$false;$motionCode=-1;$sensorStatus='NOT_TESTED';$cameraStatus='NOT_TESTED';$nativeStatus='NOT_TESTED';$nativeExit=-1;$nativeResultStatus='MISSING';$nativeStart=-1.0;$lastKernelText='';$nativeEndCount=0;$localC2Status='NOT_TESTED';$localC2Exit=-1;$localC2EndCount=0;$sleepStatus='NOT_TESTED';$sleepCycles=0;$sleepRecords=@();$sleepPause=$null
function Need([bool]$Ok,[string]$Why){if(!$Ok){throw $Why}}
function Step([string]$Text){Write-Host $Text;Add-Content -LiteralPath (Join-Path $run 'steps.txt') -Value ("$(Get-Date -Format o) $Text") -Encoding UTF8}
try{
if (-not ('FlameR11JointHost.Job' -as [type])) {
 Add-Type -TypeDefinition @'
using System;
using System.Diagnostics;
using System.IO;
using System.Text;
using System.Threading;
using System.Threading.Tasks;

namespace FlameR11JointHost {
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
 $hostJob=[FlameR11JointHost.Job]::new($adb,$args2,"$tag.out","$tag.err")
 return [pscustomobject]@{Host=$hostJob;Out="$tag.out";Err="$tag.err"}
}
function Stop-Host($J){if($null -ne $J){try{[void]$J.Host.End(0,$true)}catch{}}}
function A([string[]]$Argv,[string]$Name,[int]$Seconds=8,[switch]$Optional){
 $j=Start-HostAdb $Argv $Name
 try{
  $r=$j.Host.End($Seconds*1000,$false)
  [int]$code=$r.Code
  $txt=[FlameR11JointHost.Job]::ReadText($j.Out)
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
 Need ((S 'uname -r' 'kernel') -ceq $release.kernel_release) 'Wrong running R12 kernel'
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
 if($Mode -ceq 'Joint'){
  foreach($k in @('registry_ready','listener_registered','ssc_ready')){Need ((S "getprop vendor.flame.sensor.$k" "ssc-$k") -ceq '1') "SSC $k not ready"}
  Need ((S 'getprop vendor.flame.sensor.first_hal_started' 'ssc-first-hal-started') -ceq '1') 'Sensor HAL startup unverified'
  Need ((S 'getprop vendor.flame.sensor.recovery_attempted' 'ssc-recovery-attempted') -ceq '0') 'SSC recovery occurred in joint qualification'
  Need ((S 'getprop vendor.flame.sensor.suid_observed' 'ssc-real-suid') -ceq 'ready:r=ok,a=ok,g=ok') 'Real SSC SUID gate absent'
 }
 # Joint mode is the only reviewed R12 entry.
 $rp=@((S 'for n in /sys/class/remoteproc/remoteproc*; do [ -r $n/name ] && [ -r $n/state ] && echo $(cat $n/name):$(cat $n/state); done' 'four-remoteprocs') -split '\r?\n'|Where-Object{$_})
 Need ($rp.Count -eq 4 -and (($rp|Sort-Object)-join ',') -ceq 'adsp:running,cdsp:running,modem:running,slpi:running') 'Exactly ADSP/CDSP/modem/SLPI running required'
 if($stage -ceq 'local-codec2'){Need-Awake 'local-c2-current'}
}
function No-Early {
 Need ((S "tr -d '\000' < /proc/device-tree/soc@0/video-codec@aa00000/status" 'direct-disabled') -ceq 'disabled') 'Direct node not disabled'
 Need ((A @('shell','test ! -e /sys/bus/platform/devices/aa00000.video-codec && test ! -d /sys/module/flame_venus_gate && test ! -d /sys/module/venus_core && test ! -d /sys/module/venus_dec && test ! -d /sys/module/venus_enc && test ! -d /sys/bus/platform/drivers/qcom-venus') 'no-early-venus' 8 -Optional).Code -eq 0) 'Already enumerated/registered; stop'
 Need ((S 'cat /proc/sys/kernel/modules_disabled' 'modules-allowed') -ceq '0') 'Module loading unavailable'
}
# R12 pre-Venus sleep diagnosis. No power settings, input injection, wake lock,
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
function Sleep-GuardPassive{
 Need ($null -ne $sg -and $sg.Job.Alive) 'Sensor guard exited during sleep/wake test'
 $st=Read-GuardJson (Join-Path $sg.Dir 'guard-status.json')
 Need ($null -ne $st -and $st.state -cne 'STOP') ('Sensor guard STOP during sleep/wake: '+$st.reason)
 if($null -ne $script:sleepPause){
  Need ($st.state -ceq 'PAUSED' -and $st.sleep_pause_nonce -ceq $script:sleepPause.Nonce) 'Actual passive pause unavailable during manual sleep'
  $age=[DateTimeOffset]::UtcNow.ToUnixTimeMilliseconds()-[long]$st.host_epoch_ms
  Need ($age -ge 0 -and $age -le 15000) 'Host passive sleep monitor heartbeat stale'
 }else{Need (@('OBSERVING','READY') -ccontains $st.state) 'Sensor observation unavailable during sleep/wake'}
 # Heartbeat may legitimately pause while asleep; require fresh full nonce
 # after each wake, never during an actual suspend transaction.
 Need ($null -ne $live -and $live.Host.Alive) 'Live sleep/kernel collector lost'
}
function Wait-Awake([string]$Label,[int]$Seconds=45){
 $watch=[Diagnostics.Stopwatch]::StartNew();$last=$null
 while($watch.ElapsedMilliseconds -lt ($Seconds*1000)){
  Sleep-GuardPassive;$last=Read-WakeState $Label $true
  if($last.code -eq 0 -and $last.state -ceq 'Awake' -and $last.changing -cne 'true' -and $last.keyguard -cne 'RESTRICTED'){return $last}
  Start-Sleep -Milliseconds 1500
 }
 throw "Manual wake/unlock not observed at $Label; STOP without module load/retry"
}
function Need-Awake([string]$Label){
 $w=Read-WakeState $Label $true
 Need ($w.code -eq 0 -and $w.state -ceq 'Awake' -and $w.changing -cne 'true' -and $w.keyguard -cne 'RESTRICTED') "Keep screen awake/unlocked for $Label; STOP, no power changes"
}
function Suspend-Counters([string]$Label){
 # Exact ACK PM_SLEEP sysfs attributes; rc0 increments only success, unlike
 # printk entry/exit printed even for freezer aborts. No writing sysfs.
 $cmd='printf "mem_sleep="; cat /sys/power/mem_sleep || exit 1; printf "pm_test="; cat /sys/power/pm_test || exit 1; for n in success fail failed_freeze failed_prepare failed_suspend failed_suspend_late failed_suspend_noirq failed_resume failed_resume_early failed_resume_noirq; do printf "%s=" "$n"; cat /sys/power/suspend_stats/$n || exit 1; done; printf "slpi_crash_count="; cat /sys/devices/platform/soc/5c00000.remoteproc/flame_slpi_crash_count || exit 1'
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
function Suspend-Rows([string]$Text,[double]$After){
 # Printk-domain only; the log clock can exclude suspended duration. No
 # inferred time asleep or hardware residency from entry/exit difference.
 $records=@{}
 foreach($line in ($Text -split '\r?\n')){
  $m=[regex]::Match($line,'^\s*(?:<\d+>)?\[\s*(\d+\.\d+)\]\s+(.*)$')
  if(!$m.Success){continue}
  $ts=[double]::Parse($m.Groups[1].Value,[Globalization.CultureInfo]::InvariantCulture)
  if($ts -le $After){continue}
  $msg=$m.Groups[2].Value
  if($msg -cmatch '^PM: suspend (?:entry \([^)]+\)|exit)$'){
   if(!$records.ContainsKey($line)){$records[$line]=[pscustomobject]@{ts=$ts;msg=$msg;text=$line}}
  }
 }
 $rows=@($records.Values|Sort-Object ts);$pairs=@();$entry=$null;$other=0;$bad=0;$leadingExit=0;$seenEntry=$false
 foreach($r0 in $rows){
  if($r0.msg -cmatch '^PM: suspend entry \(([^)]+)\)$'){
   if($null -ne $entry){$bad++};$entry=$r0;$seenEntry=$true
  }elseif($null -ne $entry){
   if($entry.msg -ceq 'PM: suspend entry (s2idle)' -and $r0.ts -gt $entry.ts){$pairs+=@([pscustomobject]@{entry=$entry.ts;exit=$r0.ts})}else{$other++}
   $entry=$null
  }elseif(!$seenEntry){$leadingExit++}else{$bad++}
 }
 # A leading exit may belong to an entry before the anchor. Do not count it
 # as a new cycle, and never use it to support the success counter delta.
 return [pscustomobject]@{pairs=@($pairs);other=$other;unpaired=$bad;leading_exit=$leadingExit;pending=($null -ne $entry);raw_count=$rows.Count}
}
function Save-Sleep([object]$Record){
 $script:sleepRecords+=@($Record)
 [ordered]@{scope='manual pre-Venus s2idle, not hardware residency or biometric authentication';status=$script:sleepStatus;cycles=@($script:sleepRecords)}|ConvertTo-Json -Depth 8|Set-Content -LiteralPath (Join-Path $run 'sensor-sleep.json') -Encoding UTF8
}
function Observe-SleepCycle([int]$Number){
 $rec=[ordered]@{cycle=$Number;result='UNPROVEN';before=$null;after=$null;awake_before=$null;off=$null;awake_after=$null;pairs=@();success_delta=$null;attributable_success_delta=$null;fail_delta=$null;other_pairs=0;unpaired=0;leading_exit=0;actual_failure_logs=@();see_prepare=0;see_post=0;see_bit0=0;see_ready=0;fastrpc_next2_seen=0;guard_stage_confirmed=$false;pre_pause_confirmed=$false;passive_pause_ms=$null;reason='not_started'}
 try{
  Healthy;No-Early;Sleep-GuardPassive
  $rec.awake_before=Wait-Awake ('before-sleep-'+$Number)
  $script:sleepPause=Pause-R12SensorGuard $sg $Number;$rec.pre_pause_confirmed=$true
  $rec.before=Suspend-Counters ('before-'+$Number)
  $cycleAnchor=Kernel-LastStamp (S 'dmesg' ('sleep-anchor-'+$Number) 10)
  Need ($cycleAnchor -ge $start) 'Cannot anchor actual manual sleep cycle'
  Step "Sleep test $Number of 2: Press Power once to turn the screen off. Leave it locked/off until the next prompt (about 25 seconds)."
  $offWatch=[Diagnostics.Stopwatch]::StartNew();$off=$null
  while($offWatch.ElapsedMilliseconds -lt 45000){
   Sleep-GuardPassive;$q=Read-WakeState ('sleep-off-'+$Number)
   if($q.code -eq 0 -and @('Asleep','Dozing') -ccontains $q.state -and $q.changing -cne 'true'){$off=$q;break}
   Start-Sleep -Milliseconds 1500
  }
  Need ($null -ne $off) 'Manual screen-off sleep state was not observed; no hardware operation'
  $rec.off=$off
  # No active sensor or outer ADB polling while deliberately off. Existing
  # independent live collectors stay alive; a real failure cancels the pause.
  $dwell=[Diagnostics.Stopwatch]::StartNew()
  while($dwell.ElapsedMilliseconds -lt 25000){Sleep-GuardPassive;Start-Sleep -Milliseconds 500}
  Step "Sleep test $Number of 2: Wake and unlock the phone now. Keep it awake until the next instruction."
  $rec.awake_after=Wait-Awake ('after-sleep-'+$Number)
  $wakeProof=Resume-R12SensorGuard $sg $script:sleepPause;$script:sleepPause=$null
  $rec.guard_stage_confirmed=$true;$rec.passive_pause_ms=[long]$wakeProof.pause_ms
  Healthy;No-Early;Check-Alerts ('after-sleep-'+$Number)
  $rec.after=Suspend-Counters ('after-'+$Number)
  $rec.success_delta=[long]($rec.after.success-$rec.before.success);$rec.fail_delta=[long]($rec.after.fail-$rec.before.fail)
  Need ($rec.success_delta -ge 0 -and $rec.fail_delta -ge 0 -and $rec.before.slpi_crash_count -eq $rec.after.slpi_crash_count) 'Sleep counter regression or physical SLPI crash; STOP'
  # Merge live and immediate current dmesg; dedup exact timestamped rows.
  $proofText=$lastKernelText+"`n"+(S 'dmesg' ('sleep-final-'+$Number) 10)
  $p=Suspend-Rows $proofText $cycleAnchor
  $rec.pairs=@($p.pairs);$rec.other_pairs=$p.other;$rec.unpaired=$p.unpaired;$rec.leading_exit=$p.leading_exit
  $diag=@{}
  foreach($line in ($proofText -split '\r?\n')){
   $m=[regex]::Match($line,'^\s*(?:<\d+>)?\[\s*(\d+\.\d+)\]\s+(.*)$')
   if($m.Success -and [double]::Parse($m.Groups[1].Value,[Globalization.CultureInfo]::InvariantCulture) -gt $cycleAnchor){$diag[$line]=$m.Groups[2].Value}
  }
  $msgs=@($diag.Values)
  $rec.see_prepare=@($msgs|Where-Object{$_ -match 'Flame SEE sleepstate PREPARE awake=0'}).Count
  $rec.see_post=@($msgs|Where-Object{$_ -match 'Flame SEE sleepstate POST awake=1'}).Count
  $rec.see_bit0=@($msgs|Where-Object{$_ -match 'Flame SEE sleepstate_see bit0 asserted'}).Count
  # Initial once/ratelimited notes may predate the cycle. Informational only.
  $rec.see_ready=@(($proofText -split '\r?\n')|Where-Object{$_ -match 'Flame SEE sleepstate ready:'}|Sort-Object -Unique).Count
  $rec.fastrpc_next2_seen=@(($proofText -split '\r?\n')|Where-Object{$_ -match 'Flame SDSP next2 freezer-safe completion enabled'}|Sort-Object -Unique).Count
  # A known real device suspend/resume callback failure is not the benign
  # "no confirmed success" escape hatch (USB/observer wake can prevent entry).
  $rec.actual_failure_logs=@($diag.Keys|Where-Object{$_ -match '(?i)PM:.*(?:dpm_run_callback\(\):.*returns -[0-9]+|failed to suspend: error -[0-9]+|failed to resume: error -[0-9]+)|error:.*(?:suspend|resume).*failed|Flame SEE sleepstate (?:clear|set) failed:'})
  Need ($rec.actual_failure_logs.Count -eq 0) 'Actual device PM suspend/resume failure; STOP before Venus'
  foreach($k in @('failed_prepare','failed_suspend','failed_suspend_late','failed_suspend_noirq','failed_resume','failed_resume_early','failed_resume_noirq')){Need ($rec.after.$k -eq $rec.before.$k) "Actual device suspend/resume failure counter changed: $k; STOP"}
  Need ($rec.after.failed_freeze -ge $rec.before.failed_freeze) 'Actual suspend freezer failure counter regressed; STOP'
  Need ($p.other -eq 0 -and !$p.pending -and $p.unpaired -eq 0 -and $p.leading_exit -le 1) 'Incomplete or non-s2idle kernel sleep evidence; STOP'
  Need ($rec.success_delta -le ($rec.pairs.Count+$p.leading_exit)) 'Kernel successful suspend count exceeds observed pairs; evidence incomplete'
  # One crossing-anchor exit may account for one new success. Attribute only
  # the conservative remaining lower bound to the complete new-cycle pairs.
  $rec.attributable_success_delta=[Math]::Max([long]0,[long]($rec.success_delta-$p.leading_exit))
  # The independent resume nonce already accepted this actual postwake stage
  # using one fresh full identity/table. No duplicate or historical request.
  Need $rec.guard_stage_confirmed 'Actual postwake sensor proof absent'
  if($rec.attributable_success_delta -ge 1 -and $rec.pairs.Count -ge 1){
   $rec.result='PASS';$rec.reason='observed entered/exited s2idle and PM success increment';$script:sleepCycles++
   Step "Actual sleep/wake $Number confirmed: PM success +$($rec.success_delta), attributable +$($rec.attributable_success_delta), SLPI crash count unchanged 0."
  }else{
   $rec.result='SLEEP_UNPROVEN';$rec.reason='manual off/wake observed, no successful PM transaction; possible USB/observer wake, no cause proven'
   Step "Sleep/wake $Number: no attributable successful s2idle transaction; SLEEP_UNPROVEN, not PASS. Sensor identities/guard remain healthy."
  }
 }catch{$script:sleepStatus='STOP';$rec.result='STOP';$rec.reason=$_.Exception.Message;throw}
 finally{Save-Sleep ([pscustomobject]$rec)}
}
function Gate-Ready([bool]$Unbound){
 Healthy
 Need ((S "tr -d '\000' < /proc/device-tree/soc@0/video-codec@aa00000/status" 'direct-okay') -ceq 'okay') 'DT transition absent'
 Need ((S 'cat /sys/module/flame_venus_gate/parameters/enumerate' 'gate-param') -ceq 'Y') 'Gate parameter not confirmed'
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
  $text=[FlameR11JointHost.Job]::ReadText($live.Out)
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
 $liveText=[FlameR11JointHost.Job]::ReadText($live.Out)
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
 $basePaths=@('modules/flame_venus_gate.ko','modules/venus-core.ko','modules/venus-dec.ko','Venus/Probe-Venus.ps1','Venus/venus_probe','Venus/fixture.h264','Venus/venus-firmware.sha256','SensorGuard.ps1','SensorIntegration.ps1','MotionStep.ps1','motion/flame-r12-motion')
 $cameraPaths=@('Test-R12-Camera.ps1','Camera/FlameYuvProof.apk')
 $includesCamera=(@($m.files.PSObject.Properties.Name|Where-Object{$cameraPaths -ccontains $_}).Count -gt 0)
 $includesC2=@($m.files.PSObject.Properties.Name) -ccontains 'C2/LocalCodec2.ps1'
 $hasC2Vendor=@($m.vendor_payloads.PSObject.Properties.Name) -ccontains '/vendor/bin/flame_c2_probe'
 Need ($includesC2 -and $hasC2Vendor) 'R12 requires reviewed local C2 helper/vendor executable paired'
 if($includesC2){Need ($m.vendor_payloads.'/vendor/bin/flame_c2_probe' -ceq '633c8df48e1f252a29c977a8387cba90878456e980176c2d04c76e0bebc35c66') 'Wrong reviewed local C2 vendor executable'}
 $paths=@($basePaths);if($includesCamera){$paths+=@($cameraPaths)};if($includesC2){$paths+=@('C2/LocalCodec2.ps1')}
 Assert-Fields $m.files $paths
 Need (!$ProcessedCamera -or $includesCamera) 'Processed Camera2 APK and helper not in final reviewed lock'

 # New R12 probe/helper are pinned ONLY by root's final candidate lock.
 Need ($m.files.'Venus/fixture.h264' -ceq '57663a584bd979aa91154849f93bdc441e6b9e20287bf1407c1a8f7037ffdafd' -and $m.files.'Venus/venus-firmware.sha256' -ceq '661e6cb6b4ae5b79b32171137ed00e8f7508bd46dc4da96cc4be1a6a947d8c7e') 'Original fixture or signed firmware manifest changed'
 foreach($p in ($paths|Where-Object{$_ -like 'modules/*' -or $_ -like 'Venus/*' -or ($Mode -ceq 'Joint' -and ($cameraPaths -cnotcontains $_ -or $ProcessedCamera))})){$path=Join-Path $root $p;$sha=[string]$m.files.PSObject.Properties[$p].Value;$g=Open-ExactFile $path $sha (Get-Item -LiteralPath $path).Length;$guards+=[pscustomobject]@{Stream=$g;Path=$path;Hash=$sha}}
 Need ((A @('get-state') 'adb-state').Text -ceq 'device') 'ADB device unauthorized/offline'
 $boot=S 'cat /proc/sys/kernel/random/boot_id' 'initial-boot'
 Need ($boot -cmatch '^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$') 'Invalid boot ID'
 $systemPid=S 'pidof system_server' 'initial-system-server-pid'
 Need ($systemPid -cmatch '^[1-9][0-9]{0,9}$') 'Invalid system_server PID'
 $initialUid=S 'id -u' 'initial-uid'
 Need ($initialUid -cmatch '^[0-9]+$') 'Initial uid invalid'
 Need ($initialUid -ceq '0') 'Existing authorized adb root required for R12; STOP without adbd restart'
 $systemStart=Current-SystemStart;$canPreserve=$true
 $slot=S 'getprop ro.boot.slot_suffix' 'initial-slot'
 Need (@('_b','b') -ccontains $slot) 'Expected active Android B slot'
 Base-Identity
 Need ((S 'getprop ro.product.vendor.device' 'board') -ceq 'flame') 'Wrong board'
 $up=(S 'cat /proc/uptime' 'uptime') -split '\s+'
 Need ([double]::Parse($up[0],[Globalization.CultureInfo]::InvariantCulture) -gt 0) 'Invalid boot uptime'
 $marker=Join-Path $logRoot ("boot-"+$boot+".gate-attempted")
 Need (!(Test-Path -LiteralPath $marker)) 'Gate attempt already recorded for this boot; never delete to retry'
 $remote="/data/local/tmp/flame-venus-r12-$boot"
 Need ((A @('shell',"test ! -e $remote") 'no-remote-attempt-marker' 8 -Optional).Code -eq 0) 'Remote gate marker already present; no retry'
 if($Mode -ceq 'Joint'){
  Step 'Joint: two real sleep/wake checks BEFORE any Venus module. Then awake native Venus, local Codec2, motion and optional processed Camera2.'
 }else{
  Step 'NATIVE-ONLY: SSC/camera stability NOT tested or claimed.'
 }
 Step 'Close all camera/video clients. No automatic app launch or adb root/unroot.'
 Healthy;No-Early
 $stage='pre-enumeration'
 # Exact release-specific vendor hashes: pinned by external candidate-lock SHA.
 $vendorPaths=@($m.vendor_payloads.PSObject.Properties.Name)
 Need ($vendorPaths.Count -gt 0 -and $vendorPaths.Count -le 64) 'Missing/excessive exact vendor payload list'
 foreach($vp in $vendorPaths){Need ($vp -cmatch '^/vendor/[A-Za-z0-9_./@-]+$' -and $vp -notmatch '\.\.') 'Bad vendor path lock';$vh=[string]$m.vendor_payloads.PSObject.Properties[$vp].Value;Need ($vh -cmatch '^[0-9a-f]{64}$') 'Bad vendor payload SHA';Check-Hash $vp $vh}
 Check-Hash '/vendor/lib64/libflame_chre_sdsp.so' 'e08dcf7bae7e41f74cda44e74c82e13460092bb4c908b723bebc2bf0dbea89d9'
 $firmware=Get-Content -LiteralPath (Join-Path $root 'Venus/venus-firmware.sha256')
 Need (@($firmware).Count -eq 6) 'Original signed firmware manifest not complete'
 foreach($line in $firmware){Need ($line -cmatch '^([a-f0-9]{64})  (venus\.(?:mdt|b0[0-4]))$') 'Bad firmware manifest';$sha=$Matches[1];$name=$Matches[2];Check-Hash "/vendor/firmware/$name" $sha}
 if($Mode -ceq 'Joint'){
  $stage='sensor-stability';$sensorStatus='UNPROVEN_OR_FAILED'
  . (Join-Path $root 'SensorIntegration.ps1')
  Step 'Start passive sensor observation and verify real SSC table/identity; sleep test and native/C2 share this real observation window.'
  $sg=Start-R10SensorGuard (Join-Path $root 'SensorGuard.ps1') (Join-Path $run 'sensor-guard') $adb $Serial $release.kernel_release $boot $systemPid 420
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
 Need ((A @('shell',"test ! -e $remote") 'no-remote-attempt-marker-final' 8 -Optional).Code -eq 0) 'Remote gate marker already present; no retry'
 $past=S 'dmesg' 'before-sleep-dmesg' 10
 Need ($past -notmatch 'flame-venus-gate:.*(?:G0 explicit|GREADY|GFAIL_STOP)') 'Previous gate activity in same boot; no retry'
 # Compare printk timestamps only to same-clock pre-gate printk anchor, not BOOTTIME uptime.
 $start=-1.0
 foreach($t in [regex]::Matches($past,'(?m)^\s*(?:<\d+>)?\[\s*(\d+\.\d+)\]')){$x=[double]::Parse($t.Groups[1].Value,[Globalization.CultureInfo]::InvariantCulture);if($x -gt $start){$start=$x}}
 Need ($start -ge 0) 'No valid pre-sleep printk timestamp anchor'
 # Start continuous dmesg to PC BEFORE staging or any insmod; no dmesg -c.
 $live=Start-HostAdb @('shell','dmesg -w | head -n 50000') 'kernel-live';Start-Sleep -Milliseconds 700
 Need ($live.Host.Alive -and (Test-Path -LiteralPath $live.Out) -and (Get-Item -LiteralPath $live.Out).Length -gt 0) 'Cannot verify live kernel collector'
 $stage='sensor-suspend';$sleepStatus='UNPROVEN_OR_FAILED'
 Step 'Wake/unlock the phone first. Two manual screen-off checks occur before any Venus driver/module. No phone power commands or settings changes.'
 Observe-SleepCycle 1;Observe-SleepCycle 2
 if($sleepCycles -eq 2){$sleepStatus='PASS_TWO_OBSERVED_S2IDLE_CYCLES'}else{
  $sleepStatus='SLEEP_UNPROVEN'
  Need $AllowSleepUnproven.IsPresent 'Sleep success unproven; no permission to continue awake native/C2. No modules loaded.'
  Step 'Explicit -AllowSleepUnproven permits awake native/C2 only after healthy postwake checks. Sleep remains UNPROVEN, not PASS.'
 }
 [ordered]@{scope='manual pre-Venus s2idle, not hardware residency or biometric authentication';status=$sleepStatus;cycles=@($sleepRecords)}|ConvertTo-Json -Depth 8|Set-Content -LiteralPath (Join-Path $run 'sensor-sleep.json') -Encoding UTF8
 Step 'Sleep observation finished. Keep the phone awake and unlocked now; do not turn screen off until native/C2 and camera diagnostics finish.'
 Healthy;No-Early;Need-Awake 'pre-enumeration';Check-Alerts 'after-sleep-window'
 $stage='pre-enumeration'
 [void](S 'cat /proc/uptime' 'pre-gate-uptime')
 # Atomic host marker and fixed per-boot remote directory; intentionally retained.
 $mk=[IO.File]::Open($marker,[IO.FileMode]::CreateNew,[IO.FileAccess]::Write,[IO.FileShare]::None);$mk.Dispose();$attempted=$true
 [void](A @('shell',"umask 077; mkdir $remote") 'create-attempt-dir' 8)
 foreach($name in @('flame_venus_gate.ko','venus-core.ko','venus-dec.ko')){
  $local=Join-Path $root ("modules/"+$name);$sha=[string]$m.files.PSObject.Properties["modules/$name"].Value
  [void](A @('push',$local,"$remote/$name") 'stage-reviewed-module' 15)
  [void](A @('shell',"chmod 400 $remote/$name") 'read-only-module' 8)
  Check-Hash "$remote/$name" $sha
 }
 Healthy;No-Early;Need-Awake 'before-gate';Check-Alerts 'before-gate'
 if($Mode -ceq 'Joint'){Request-R10SensorStage $sg 'before-gate'}
 $stage='enumerate';Step 'ONE direct enumeration; no PAS/MMIO until GREADY.'
 Check-Hash "$remote/flame_venus_gate.ko" ([string]$m.files.'modules/flame_venus_gate.ko')
 [void](A @('shell',"insmod $remote/flame_venus_gate.ko enumerate=1") 'insmod-gate-once' 25)
 Gate-Ready $true;Healthy;Check-Alerts 'after-gate'
 if($Mode -ceq 'Joint'){Request-R10SensorStage $sg 'after-gate'}
 $stage='core';Need-Awake 'before-core';Step 'GREADY + exclusive strict DMA confirmed. Load native core profile456 once.'
 Check-Hash "$remote/venus-core.ko" ([string]$m.files.'modules/venus-core.ko')
 # Timestamp anchor in the same printk clock, before this sole core load.
 $coreStart=Kernel-LastStamp (S 'dmesg' 'before-core-phase-dmesg' 10)
 Need ($coreStart -ge $start -and $live.Host.Alive) 'Cannot anchor exact current core attempt'
 [void](A @('shell',"insmod $remote/venus-core.ko flame_sm8150_decode=1 flame_sm8150_qtbl=456") 'insmod-core-once' 35)
 Same-Boot
 Need ((S 'cat /sys/bus/platform/devices/aa00000.video-codec/flame_status' 'hfi-status') -ceq 'HFI_READY_UNVERIFIED_FRAME profile=456') 'HFI not ready; no decoder load'
 Need ((S 'readlink -f /sys/bus/platform/devices/aa00000.video-codec/driver' 'driver') -match '/qcom-venus$') 'Physical driver not bound'
 Need ((S 'cat /sys/module/venus_core/parameters/flame_sm8150_decode' 'decode-optin') -ceq 'Y' -and (S 'cat /sys/module/venus_core/parameters/flame_sm8150_qtbl' 'profile') -ceq '456') 'Core params mismatch'
 Healthy;Verify-CoreProof;Check-Alerts 'after-core'
 if($Mode -ceq 'Joint'){Request-R10SensorStage $sg 'after-core'}
 Need ((A @('shell','test ! -d /sys/module/venus_dec && test ! -d /sys/module/venus_enc') 'no-auto-decoder-before-load' 8 -Optional).Code -eq 0) 'Unexpected preloaded decoder/encoder; no manual load'
 $stage='decoder';Need-Awake 'before-decoder';Step 'Native decoder only; Android MediaCodec remains OFF.'
 Check-Hash "$remote/venus-dec.ko" ([string]$m.files.'modules/venus-dec.ko')
 [void](A @('shell',"insmod $remote/venus-dec.ko") 'insmod-decoder-once' 25)
 Gate-Ready $false;Healthy
 $opt=S 'cat /sys/module/venus_dec/parameters/flame_android_c2' 'android-c2-off'
 Need ($opt -ceq 'N') 'Android C2 access unexpectedly enabled'
 Need ((A @('shell','test -d /sys/module/venus_dec && test ! -d /sys/module/venus_enc') 'decoder-only' 8 -Optional).Code -eq 0) 'Native decoder/encoder state mismatch'
 $nodes=@()
 $inventory=S 'for n in /sys/class/video4linux/video*; do [ -r $n/name ] || continue; echo ${n##*/}:$(cat $n/name):$(readlink -f $n/device); done' 'exact-physical-decoder'
 foreach($line in ($inventory -split '\r?\n')){if($line -cmatch '^(video[0-9]{1,3}):qcom-venus-decoder:.*/aa00000\.video-codec(?:/.*)?$'){$nodes+=('/dev/'+$Matches[1])}}
 Need ($nodes.Count -eq 1 -and $nodes[0] -cmatch '^/dev/video[0-9]{1,3}$') 'Expected exactly one physical reviewed Venus node';$node=$nodes[0]
 Check-Alerts 'after-decoder'
 if($Mode -ceq 'Joint'){Request-R10SensorStage $sg 'after-decoder'}
 $stage='decode';Need-Awake 'before-native';$nativeStatus='UNPROVEN_OR_FAILED'
 # Native phase anchor uses printk monotonic timestamps, never /proc/uptime.
 $nativeStart=Kernel-LastStamp (S 'dmesg' 'before-native-phase-dmesg' 10)
 Need ($nativeStart -ge $coreStart -and $live.Host.Alive) 'Cannot anchor native session proof'
 & powershell.exe -NoProfile -ExecutionPolicy Bypass -File (Join-Path $root 'Venus/Probe-Venus.ps1') -Serial $Serial -Device $node -Profile 456 -RunReviewed -Adb $adb -LogRoot (Join-Path $run 'hardware-output')
 $nativeExit=$LASTEXITCODE
 # ALWAYS preserve child status and read kernel alerts even when rc != 0.
 $results=@(Get-ChildItem -LiteralPath (Join-Path $run 'hardware-output') -Filter 'result.json' -Recurse -File -ErrorAction SilentlyContinue)
 $r=$null
 if($results.Count -eq 1){
  try{$r=Get-Content -LiteralPath $results[0].FullName -Raw|ConvertFrom-Json;$nativeResultStatus=[string]$r.status}catch{$nativeResultStatus='INVALID_JSON'}
 }elseif($results.Count -gt 1){$nativeResultStatus='DUPLICATE'}
 Step "Native child exit=$nativeExit result=$nativeResultStatus"
 $stage='post-native-evidence'
 Check-Alerts 'after-native'
 # Exact actual A4 END proof; dedup identical live/snapshot timestamp rows.
 $endRows=@(Native-EndRows $lastKernelText $nativeStart);$nativeEndCount=$endRows.Count
 $endRows|Set-Content -LiteralPath (Join-Path $run 'native-end-ack.txt') -Encoding UTF8
 Need ($nativeExit -eq 0 -and $null -ne $r) 'Native frame test failed or cleanup unverified; evidence preserved'
 Need ($r.status -ceq 'PASS_HW_DECODE' -and $r.boot_id -ceq $boot -and $r.profile -ceq '456' -and $r.node -ceq $node -and $r.probe_exit -eq 0 -and $r.same_boot -eq $true -and $r.enforcing_after -ceq 'Enforcing' -and $r.new_kernel_alerts -eq 0 -and $r.cleanup_allowed -eq $true -and $r.firmware_release_verified -eq $true -and $r.actual_firmware_end_count -eq 1 -and $r.elf_sha256 -ceq $m.files.'Venus/venus_probe' -and $r.fixture_sha256 -ceq $m.files.'Venus/fixture.h264') 'Native result proof invalid'
 Need ($nativeEndCount -eq 1) 'Unique actual HFI session END success not proven'
 $nr=$r.native_result
 Need ($null -ne $nr -and $nr.status -ceq 'PASS_HW_DECODE' -and $nr.code -eq 0 -and $nr.stage -ceq 'complete' -and $nr.submitted -eq 24 -and $nr.consumed -eq 24 -and $nr.frames -eq 24 -and $nr.matched -eq 24 -and $nr.ts_matches -eq 24 -and $nr.source -eq 1 -and $nr.stop -eq 1 -and $nr.last -eq 1 -and $nr.eos -eq 1 -and $nr.cleaned -eq 1) 'Exact real native counters not proven'

 Same-Boot
 Need ((S 'cat /sys/bus/platform/devices/aa00000.video-codec/flame_status' 'post-native-physical-hfi') -ceq 'HFI_READY_UNVERIFIED_FRAME profile=456') 'Physical core failed following release'
 Check-Alerts 'final-native'
 $lastSnapshot=S 'dmesg' 'final-native-dmesg' 8
 Same-Boot
 $liveFile=$live.Out;$liveWasAlive=$live.Host.Alive;$liveEnd=$live.Host.End(0,$true)
 Need ($liveWasAlive -and !$liveEnd.NaturalExit -and $liveEnd.DrainComplete -and $liveEnd.Exited) 'Live kernel log final drain/stop unverified'
 $live=$null
 $drainedText=[FlameR11JointHost.Job]::ReadText($liveFile)
 Need (@($drainedText -split '\r?\n').Count -lt 50000) 'Live kernel log cap reached during final drain'
 Scan-KernelText ($lastKernelText+"`n"+$lastSnapshot+"`n"+$drainedText) 'final-drained'
 $endRows=@(Native-EndRows $lastKernelText $nativeStart);$nativeEndCount=$endRows.Count
 $endRows|Set-Content -LiteralPath (Join-Path $run 'native-end-ack.txt') -Encoding UTF8
 Need ($nativeEndCount -eq 1) 'Unique actual HFI END lost or duplicated in final evidence'
 $nativeStatus='PASS_NATIVE_VENUS_24'
 Step 'Real native 24-frame proof and actual END confirmed. Global Android C2/encoder remain OFF; no further native attempt.'
 if($Mode -ceq 'Joint'){
  # Native proof is retained if the later independent local C2/sensor/camera gate fails.
  Request-R10SensorStage $sg 'after-native'
  Healthy
  if($includesC2){
   $stage='local-codec2';Need-Awake 'before-local-c2'
   Step 'One actual local Codec2 ComponentStore session after native END. No global registration/discovery, no encoder.'
   . (Join-Path $root 'C2/LocalCodec2.ps1')
   $nativeStdout=Join-Path $results[0].DirectoryName 'probe.stdout.txt'
   Invoke-R12LocalCodec2 '/vendor/bin/flame_c2_probe' ([string]$m.vendor_payloads.'/vendor/bin/flame_c2_probe') $nativeStdout (Join-Path $root 'Venus/fixture.h264') ([string]$m.files.'Venus/fixture.h264') @($endRows)
  }else{$localC2Status='NOT_INCLUDED'}
  Healthy
  # Manual stimuli and processed Camera2 diagnose within the SAME observation.
  $stage='motion';Need $sg.Job.Alive 'Sensor guard exited after native'
  & powershell.exe -NoProfile -ExecutionPolicy Bypass -File (Join-Path $root 'MotionStep.ps1') -Adb $adb -Serial $Serial -MotionBinary (Join-Path $root 'motion/flame-r12-motion') -ExpectedSHA ([string]$m.files.'motion/flame-r12-motion') -OutputDir (Join-Path $run 'motion') -Reviewed
  $motionCode=$LASTEXITCODE
  Need (@(0,4) -contains $motionCode) 'Sensor motion transport/cleanup failure'
  if($motionCode -eq 4){Step 'Physical stimulus subset remains UNPROVEN.'}
  Healthy
  if($ProcessedCamera){
   $stage='camera';$cameraStatus='UNPROVEN_OR_FAILED';Need $sg.Job.Alive 'Sensor guard exited before camera'
   Step 'Native session closed. Open the preinstalled Flame YUV Proof Camera2 test only when prompted; no GCam/RAW/recording.'
   & powershell.exe -NoProfile -ExecutionPolicy Bypass -File (Join-Path $root 'Test-R12-Camera.ps1') -Serial $Serial -ProcessedProof -ExpectedYuvApkSHA ([string]$m.files.'Camera/FlameYuvProof.apk') -OutputDir (Join-Path $run 'camera')
   $cameraExit=$LASTEXITCODE
   Need ($cameraExit -eq 0) 'Processed Camera2 diagnostic not proven; native result retained'
   $cameraStatus='PASS_PROCESSED_CAMERA2_RAW_GCAM_UNPROVEN'
   Healthy
   Need ((S 'cat /sys/bus/platform/devices/aa00000.video-codec/flame_status' 'post-camera-hfi') -ceq 'HFI_READY_UNVERIFIED_FRAME profile=456') 'Core no longer ready after camera; stop'
  }else{$cameraStatus='SKIPPED_OPTIONAL'}
  $stage='sensor-stability'
  Step 'Finish remaining continuous observation; no further hardware operation.'
  Wait-R10SensorReady $sg
  Complete-R10SensorGuard $sg;$sgDone=$true;$sensorStatus='PASS_OBSERVED_WINDOW'
  Healthy
 }else{$localC2Status='SKIPPED_NATIVE_ONLY'}
 $stage='done'
 Step ('R12 qualification mode='+$Mode+' completed. Native and local C2 status separate; sensor/camera scopes separate, global Android MediaCodec OFF/unproven.')
 [ordered]@{status='PASS_NATIVE_VENUS_24';scope=$Mode;native_status=$nativeStatus;native_child_exit=$nativeExit;native_result_status=$nativeResultStatus;native_end_ack_count=$nativeEndCount;local_codec2=$localC2Status;local_c2_child_exit=$localC2Exit;local_c2_end_ack_count=$localC2EndCount;camera_status=$cameraStatus;motion_exit=$motionCode;boot_id=$boot;system_server_pid=$systemPid;system_server_start_ticks=$systemStart;profile='456';node=$node;android_codec2='OFF_UNPROVEN';candidate_lock_sha256=$expected;sensor_stability=$sensorStatus;sensor_sleep=$sleepStatus;sleep_passed_cycles=$sleepCycles;core_proof_verified=$coreProofVerified;paired_fallback_count=$fallbackExempt.Count}|ConvertTo-Json|Set-Content -LiteralPath (Join-Path $run 'summary.json') -Encoding UTF8
 $finished=$true
} catch {
 Step ("STOP at "+$stage+": "+$_.Exception.Message)
 if($canPreserve){try{Preserve}catch{Step 'Device unavailable; PC live dmesg retained. Collect pstore after safe MANUAL RAM recovery if needed.'}}
 [ordered]@{status='STOP';scope=$Mode;native_status=$nativeStatus;native_child_exit=$nativeExit;native_result_status=$nativeResultStatus;native_end_ack_count=$nativeEndCount;local_codec2=$localC2Status;local_c2_child_exit=$localC2Exit;local_c2_end_ack_count=$localC2EndCount;camera_status=$cameraStatus;motion_exit=$motionCode;stage=$stage;boot_id=$boot;system_server_pid=$systemPid;system_server_start_ticks=$systemStart;attempted=$attempted;android_codec2='NOT_ENABLED';sensor_stability=$sensorStatus;sensor_sleep=$sleepStatus;sleep_passed_cycles=$sleepCycles;core_proof_verified=$coreProofVerified;paired_fallback_count=$fallbackExempt.Count}|ConvertTo-Json|Set-Content -LiteralPath (Join-Path $run 'summary.json') -Encoding UTF8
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
