#requires -Version 5.1
# One explicit, isolated native Venus qualification on the SAME R10 boot.
# No flash/fastboot, C2 registration/opt-in, reboot, reset, unbind or reload.
[CmdletBinding()]
param(
 [Parameter(Mandatory=$true)][ValidatePattern('^[A-Za-z0-9_.:-]+$')][string]$Serial,
 [Parameter(Mandatory=$true)][ValidatePattern('^[0-9a-fA-F]{64}$')][string]$CandidateLockSHA
)
$ErrorActionPreference='Stop'
. (Join-Path $PSScriptRoot 'Common.ps1')
$release=Get-ReleaseLock
$root=$script:PackageRoot
$adb=Join-Path (Split-Path -Parent $root) 'adb.exe'
if(!(Test-Path -LiteralPath $adb -PathType Leaf)){throw 'Place Flame-R10 inside original platform-tools (adb.exe one level above).'}
Remove-Item Env:ANDROID_SERIAL -ErrorAction SilentlyContinue
$logRoot=Join-Path $root 'VenusLogs';[void](New-Item -ItemType Directory -Force -Path $logRoot)
$run=Join-Path $logRoot ('R10-Venus-'+(Get-Date -Format 'yyyyMMdd-HHmmss')+'-'+[guid]::NewGuid().ToString('N').Substring(0,6))
[void](New-Item -ItemType Directory -Path $run)
$script:seqNum=0;$live=$null;$guards=@();$boot='';$systemPid='';$slot='';$remote='';$attempted=$false;$finished=$false;$stage='preflight';$sg=$null;$sgDone=$false;$motionCode=-1
function Need([bool]$Ok,[string]$Why){if(!$Ok){throw $Why}}
function Step([string]$Text){Write-Host $Text;Add-Content -LiteralPath (Join-Path $run 'steps.txt') -Value ("$(Get-Date -Format o) $Text") -Encoding UTF8}
if (-not ('FlameR10HostFix.Job' -as [type])) {
 Add-Type -TypeDefinition @'
using System;
using System.Diagnostics;
using System.IO;
using System.Text;
using System.Threading;
using System.Threading.Tasks;

namespace FlameR10HostFix {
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
function Start-HostAdb([string[]]$Argv,[string]$Name){
 $script:seqNum++
 $tag=Join-Path $run ('{0:D3}-{1}' -f $script:seqNum,$Name)
 $args2=(@('-s',$Serial)+$Argv|ForEach-Object {Quote-ProcessArg $_}) -join ' '
 $hostJob=[FlameR10HostFix.Job]::new($adb,$args2,"$tag.out","$tag.err")
 return [pscustomobject]@{Host=$hostJob;Out="$tag.out";Err="$tag.err"}
}
function Stop-Host($J){if($null -ne $J){try{[void]$J.Host.End(0,$true)}catch{}}}
function A([string[]]$Argv,[string]$Name,[int]$Seconds=8,[switch]$Optional){
 $j=Start-HostAdb $Argv $Name
 try{
  $r=$j.Host.End($Seconds*1000,$false)
  [int]$code=$r.Code
  $txt=[FlameR10HostFix.Job]::ReadText($j.Out)
  if(!$Optional -and $code -ne 0){throw "$Name rc=$code actual=$($r.ActualExitCode) drained=$($r.DrainComplete); STOP, no retry. $run"}
  return [pscustomobject]@{Code=$code;Text=$txt.Trim();DrainComplete=$r.DrainComplete}
 }finally{Stop-Host $j}
}
function S([string]$Command,[string]$Name,[int]$Seconds=8){return (A @('shell',$Command) $Name $Seconds).Text}
function Check-Hash([string]$Remote,[string]$SHA){
 $row=(S "sha256sum $Remote" 'remote-sha') -split '\s+'
 Need ($row.Count -ge 2 -and $row[0] -ceq $SHA) "Remote SHA mismatch: $Remote"
}
function Same-Boot{
 Need ((S 'cat /proc/sys/kernel/random/boot_id' 'boot-id') -ceq $boot) 'Boot changed / adb lost'
 Need ((S 'uname -r' 'kernel') -ceq $release.kernel_release) 'Wrong running R10 kernel'
 Need ((S 'getenforce' 'enforcing') -ceq 'Enforcing') 'SELinux not Enforcing'
 Need ((S 'getprop sys.boot_completed' 'boot-completed') -ceq '1') 'Android desktop not ready'
 Need ((S 'pidof system_server' 'system-server-pid') -ceq $systemPid) 'system_server restarted or absent'
 Need ((S 'getprop ro.boot.slot_suffix' 'slot') -ceq $slot) 'Unexpected active slot change'
}
function Healthy {
 Same-Boot
 Need ((S 'getprop ro.product.vendor.device' 'board') -ceq 'flame') 'Wrong board'
 foreach($k in @('registry_ready','listener_registered','ssc_ready')){Need ((S "getprop vendor.flame.sensor.$k" "ssc-$k") -eq '1') "SSC $k not ready"}
 Need ((S 'getprop vendor.flame.sensor.first_hal_started' 'ssc-first-hal-started') -ceq '1') 'Sensor HAL startup unverified'
 Need ((S 'getprop vendor.flame.sensor.recovery_attempted' 'ssc-recovery-attempted') -ceq '0') 'SSC recovery occurred on this boot; no Venus gate'
 Need ((S 'getprop vendor.flame.sensor.suid_observed' 'ssc-real-suid') -ceq 'ready:r=ok,a=ok,g=ok') 'Real R7 SUID gate absent'
 $rp=@((S 'for n in /sys/class/remoteproc/remoteproc*; do [ -r $n/state ] && echo $(cat $n/name):$(cat $n/state); done' 'four-remoteprocs') -split '\r?\n'|Where-Object{$_})
 Need ($rp.Count -eq 4 -and @($rp|Where-Object{$_ -cnotmatch ':running$'}).Count -eq 0 -and @($rp|Sort-Object -Unique).Count -eq 4) 'Exactly four distinct running remoteproc required'
}
function No-Early {
 Need ((S "tr -d '\000' < /proc/device-tree/soc@0/video-codec@aa00000/status" 'direct-disabled') -ceq 'disabled') 'Direct node not disabled'
 Need ((A @('shell','test ! -e /sys/bus/platform/devices/aa00000.video-codec && test ! -d /sys/module/flame_venus_gate && test ! -d /sys/module/venus_core && test ! -d /sys/module/venus_dec && test ! -d /sys/module/venus_enc && test ! -d /sys/bus/platform/drivers/qcom-venus') 'no-early-venus' 8 -Optional).Code -eq 0) 'Already enumerated/registered; stop'
 Need ((S 'cat /proc/sys/kernel/modules_disabled' 'modules-allowed') -ceq '0') 'Module loading unavailable'
}
function Gate-Ready([bool]$Unbound){
 Same-Boot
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
function Check-Alerts([string]$Label){
 Need ($null -ne $live -and $live.Host.Alive) 'Live kernel collector lost'
 $current=S 'dmesg' ("alerts-"+$Label) 10
 $liveText=[FlameR10HostFix.Job]::ReadText($live.Out)
 Need (@($liveText -split '\r?\n').Count -lt 50000) 'Live kernel log cap reached; evidence incomplete'
 $kernelText=$liveText+"`n"+$current
 Need ($current -match '\[\s*\d+\.\d+\]') 'Cannot verify monotonic kernel evidence'
 $alerts=@()
 foreach($line in ($kernelText -split '\r?\n')){
  $t=[regex]::Match($line,'^\s*(?:<\d+>)?\[\s*(\d+\.\d+)\]')
  if($t.Success -and [double]::Parse($t.Groups[1].Value,[Globalization.CultureInfo]::InvariantCulture) -ge $start -and
    $line -match '(?i)kernel panic|watchdog.{0,80}(bite|fatal)|arm-smmu.{0,80}fault|iommu.{0,80}fault|flame-venus-gate:.{0,80}GFAIL_STOP|venus.{0,120}(fatal|sys.?error|session.?error|timed? ?out|timeout|FAILED_(QUARANTINED|STOPPED)|PAS.{0,40}fail|firmware.{0,40}fail|HFI.{0,40}fail)|video-codec.{0,120}(fatal|session.?error|sys.?error|timeout|failed)|avc:.{0,200}denied.{0,200}(venus|video[0-9]+|video_device|video-codec)'){
    $alerts+=$line
  }
 }
 $alerts|Set-Content -LiteralPath (Join-Path $run ("alerts-"+$Label+".txt"))
 Need ($alerts.Count -eq 0) "New serious kernel alert before/at $Label; stop now"
}
function Preserve {
 [void](A @('shell','dmesg') 'final-dmesg' 8 -Optional)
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
 $expected=$CandidateLockSHA.ToLowerInvariant()
 $lg=Open-ExactFile $lockPath $expected $len;$guards+=[pscustomobject]@{Stream=$lg;Path=$lockPath;Hash=$expected}
 $rd=[IO.StreamReader]::new($lg,[Text.Encoding]::UTF8,$true,4096,$true);try{$m=$rd.ReadToEnd()|ConvertFrom-Json}finally{$rd.Dispose()}
 Assert-Fields $m @('schema','reviewed','kernel_release','dt_mode','profile','files','vendor_payloads')
 Need ($m.schema -eq 1 -and $m.reviewed -eq $true -and $m.kernel_release -ceq $release.kernel_release -and $m.dt_mode -ceq 'direct-disabled' -and [string]$m.profile -ceq '456') 'Wrong or unreviewed candidate lock'
 $paths=@('modules/flame_venus_gate.ko','modules/venus-core.ko','modules/venus-dec.ko','Venus/Probe-Venus.ps1','Venus/venus_probe','Venus/fixture.h264','Venus/venus-firmware.sha256','SensorGuard.ps1','R10-SensorIntegration.ps1','MotionStep.ps1','motion/flame-r10-motion')
 Assert-Fields $m.files $paths
 Need ($m.files.'Venus/Probe-Venus.ps1' -ceq '1936634998d9403bc56d19ab7b325bf325df8d1f10fde65e37275113c52db19d' -and $m.files.'Venus/venus_probe' -ceq '7a861602da35a53039f56657da85c82a82c51e617e50b09976611445cce0a558' -and $m.files.'Venus/fixture.h264' -ceq '57663a584bd979aa91154849f93bdc441e6b9e20287bf1407c1a8f7037ffdafd' -and $m.files.'Venus/venus-firmware.sha256' -ceq '661e6cb6b4ae5b79b32171137ed00e8f7508bd46dc4da96cc4be1a6a947d8c7e') 'Native probe or original firmware manifest changed'
 foreach($p in $paths){$path=Join-Path $root $p;$sha=[string]$m.files.PSObject.Properties[$p].Value;$g=Open-ExactFile $path $sha (Get-Item -LiteralPath $path).Length;$guards+=[pscustomobject]@{Stream=$g;Path=$path;Hash=$sha}}
 $camera=Join-Path $root 'Test-R10-Camera.ps1'
 $cg=Open-ExactFile $camera '25731dda0234e0489b637bba901ae7ba59f762a297d21270788fec3c7f808835' 26711
 $guards+=[pscustomobject]@{Stream=$cg;Path=$camera;Hash='25731dda0234e0489b637bba901ae7ba59f762a297d21270788fec3c7f808835'}
 Need ((A @('get-state') 'adb-state').Text -ceq 'device') 'ADB device unauthorized/offline'
 $boot=S 'cat /proc/sys/kernel/random/boot_id' 'initial-boot'
 Need ($boot -cmatch '^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$') 'Invalid boot ID'
 $systemPid=S 'pidof system_server' 'initial-system-server-pid'
 Need ($systemPid -cmatch '^[1-9][0-9]{0,9}$') 'Invalid system_server PID'
 $slot=S 'getprop ro.boot.slot_suffix' 'initial-slot'
 Need (@('_b','b') -ccontains $slot) 'Expected active Android B slot'
 Same-Boot
 Need ((S 'getprop ro.product.vendor.device' 'board') -ceq 'flame') 'Wrong board'
 $up=(S 'cat /proc/uptime' 'uptime') -split '\s+'
 Need ([double]::Parse($up[0],[Globalization.CultureInfo]::InvariantCulture) -gt 0) 'Invalid boot uptime' # 420s continuous passive guard below replaces an unobserved pre-wait
 $marker=Join-Path $logRoot ("boot-"+$boot+".gate-attempted")
 Need (!(Test-Path -LiteralPath $marker)) 'Gate attempt already recorded for this boot; never delete to retry'
 $remote="/data/local/tmp/flame-venus-r10-$boot"
 Need ((A @('shell',"test ! -e $remote") 'no-remote-attempt-marker' 8 -Optional).Code -eq 0) 'Remote gate marker already present; no retry'
 # Camera evidence FIRST, ordinary shell synthetic allocation then one
 # separately authorized adb root only if needed. The camera script owns root.
 $stage='camera'
 $uid=S 'id -u' 'initial-uid'
 $allowRoot=$false
 if($uid -ne '0'){
  $allowRoot=((Read-Host 'Camera runs first. Venus requires root: type ROOT to authorize one adb root attempt (otherwise camera only, STOP before Venus)') -ceq 'ROOT')
 }
 Step 'Camera first: close all camera/video clients, follow the brief preview prompts. No automatic app launch.'
 $ca=@('-NoProfile','-ExecutionPolicy','Bypass','-File',$camera,'-Serial',$Serial);if($allowRoot){$ca+='-AllowAdbRoot'}
 & powershell.exe @ca
 Need ($LASTEXITCODE -eq 0) 'Camera diagnostic incomplete/unstable; no Venus actions'
 Same-Boot
 Need ((S 'id -u' 'root-after-camera') -eq '0') 'Root unavailable or not authorized; no retry. Camera evidence preserved.'
 $stage='sensor-stability'
 . (Join-Path $root 'R10-SensorIntegration.ps1')
 Healthy;No-Early
 # Exact release-specific vendor hashes: pinned by external candidate-lock SHA.
 $vendorPaths=@($m.vendor_payloads.PSObject.Properties.Name)
 Need ($vendorPaths.Count -gt 0 -and $vendorPaths.Count -le 30) 'Missing or excessive exact vendor payload list'
 foreach($vp in $vendorPaths){Need ($vp -cmatch '^/vendor/[A-Za-z0-9_./@-]+$' -and $vp -notmatch '\.\.') 'Bad vendor path lock';$vh=[string]$m.vendor_payloads.PSObject.Properties[$vp].Value;Need ($vh -cmatch '^[0-9a-f]{64}$') 'Bad vendor payload SHA';Check-Hash $vp $vh}
 Step 'Observe SSC continuously for seven minutes (no additional root or module load).'
 $sensorGuardPath=Join-Path $root 'SensorGuard.ps1'
 $sg=Start-R10SensorGuard $sensorGuardPath (Join-Path $run 'sensor-guard') $adb $Serial $release.kernel_release $boot $systemPid 420
 Wait-R10SensorReady $sg
 $motionStepPath=Join-Path $root 'MotionStep.ps1';$motionPath=Join-Path $root 'motion/flame-r10-motion'
 & powershell.exe -NoProfile -ExecutionPolicy Bypass -File $motionStepPath -Adb $adb -Serial $Serial -MotionBinary $motionPath -ExpectedSHA ([string]$m.files.'motion/flame-r10-motion') -OutputDir (Join-Path $run 'motion') -Reviewed
 $motionCode=$LASTEXITCODE
 Need (@(0,4) -contains $motionCode) 'Sensor sampling transport/identity/cleanup failure; no Venus action'
 if($motionCode -eq 4){Step 'Some physical sensor stimuli unproven; stability gate remains independently required.'}
 Same-Boot;Healthy;No-Early
 Step 'Confirm you heard working speaker sound, saw real motion/rotation sensor response, camera evidence was saved and all camera/video apps are CLOSED.'
 Need ((Read-Host 'Type VENUS456 to authorize ONE explicit native gate + core + decoder + real 24-frame probe, or anything else to stop') -ceq 'VENUS456') 'Native gate not authorized'
 $stage='pre-enumeration';Healthy;No-Early
 Check-Hash '/vendor/lib64/libflame_chre_sdsp.so' 'e08dcf7bae7e41f74cda44e74c82e13460092bb4c908b723bebc2bf0dbea89d9'
 $firmware=Get-Content -LiteralPath (Join-Path $root 'Venus/venus-firmware.sha256')
 Need (@($firmware).Count -eq 6) 'Original signed firmware manifest not complete'
 foreach($line in $firmware){Need ($line -cmatch '^([a-f0-9]{64})  (venus\.(?:mdt|b0[0-4]))$') 'Bad firmware manifest';$sha=$Matches[1];$name=$Matches[2];Check-Hash "/vendor/firmware/$name" $sha}
 $past=S 'dmesg' 'before-gate-dmesg' 10
 Need ($past -notmatch 'flame-venus-gate:.*(?:G0 explicit|GREADY|GFAIL_STOP)') 'Previous gate activity in same boot; no retry'
 # Compare printk timestamps only to same-clock pre-gate printk anchor, not BOOTTIME uptime.
 $start=-1.0
 foreach($t in [regex]::Matches($past,'(?m)^\s*(?:<\d+>)?\[\s*(\d+\.\d+)\]')){$x=[double]::Parse($t.Groups[1].Value,[Globalization.CultureInfo]::InvariantCulture);if($x -gt $start){$start=$x}}
 Need ($start -ge 0) 'No valid pre-gate printk timestamp anchor'
 # Start continuous dmesg to PC BEFORE staging or any insmod; no dmesg -c.
 $live=Start-HostAdb @('shell','dmesg -w | head -n 50000') 'kernel-live';Start-Sleep -Milliseconds 700
 Need ($live.Host.Alive -and (Test-Path -LiteralPath $live.Out) -and (Get-Item -LiteralPath $live.Out).Length -gt 0) 'Cannot verify live kernel collector'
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
 Healthy;No-Early;Check-Alerts 'before-gate'
 Request-R10SensorStage $sg 'before-gate'
 $stage='enumerate';Step 'ONE direct enumeration; no PAS/MMIO until GREADY.'
 Check-Hash "$remote/flame_venus_gate.ko" ([string]$m.files.'modules/flame_venus_gate.ko')
 [void](A @('shell',"insmod $remote/flame_venus_gate.ko enumerate=1") 'insmod-gate-once' 25)
 Gate-Ready $true;Healthy;Check-Alerts 'after-gate'
 Request-R10SensorStage $sg 'after-gate'
 $stage='core';Step 'GREADY + exclusive strict DMA confirmed. Load native core profile456 once.'
 Check-Hash "$remote/venus-core.ko" ([string]$m.files.'modules/venus-core.ko')
 [void](A @('shell',"insmod $remote/venus-core.ko flame_sm8150_decode=1 flame_sm8150_qtbl=456") 'insmod-core-once' 35)
 Same-Boot
 Need ((S 'cat /sys/bus/platform/devices/aa00000.video-codec/flame_status' 'hfi-status') -ceq 'HFI_READY_UNVERIFIED_FRAME profile=456') 'HFI not ready; no decoder load'
 Need ((S 'readlink -f /sys/bus/platform/devices/aa00000.video-codec/driver' 'driver') -match '/qcom-venus$') 'Physical driver not bound'
 Need ((S 'cat /sys/module/venus_core/parameters/flame_sm8150_decode' 'decode-optin') -ceq 'Y' -and (S 'cat /sys/module/venus_core/parameters/flame_sm8150_qtbl' 'profile') -ceq '456') 'Core params mismatch'
 Healthy;Check-Alerts 'after-core'
 Request-R10SensorStage $sg 'after-core'
 Need ((A @('shell','test ! -d /sys/module/venus_dec && test ! -d /sys/module/venus_enc') 'no-auto-decoder-before-load' 8 -Optional).Code -eq 0) 'Unexpected preloaded decoder/encoder; no manual load'
 $stage='decoder';Step 'Native decoder only; Android MediaCodec remains OFF.'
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
 Request-R10SensorStage $sg 'after-decoder'
 $stage='decode'
 & powershell.exe -NoProfile -ExecutionPolicy Bypass -File (Join-Path $root 'Venus/Probe-Venus.ps1') -Serial $Serial -Device $node -Profile 456 -RunReviewed -Adb $adb -LogRoot (Join-Path $run 'hardware-output')
 Need ($LASTEXITCODE -eq 0) 'Native frame test failed or cleanup unverified'
 $results=@(Get-ChildItem -LiteralPath (Join-Path $run 'hardware-output') -Filter 'result.json' -Recurse -File)
 Need ($results.Count -eq 1) 'Missing/duplicate native result';$r=Get-Content -LiteralPath $results[0].FullName -Raw|ConvertFrom-Json
 Need ($r.status -ceq 'PASS_HW_DECODE' -and $r.boot_id -ceq $boot -and $r.profile -ceq '456' -and $r.node -ceq $node) 'Native proof invalid'
 Healthy;Need ($live.Host.Alive) 'Live collector lost'
 Check-Alerts 'after-native'
 Request-R10SensorStage $sg 'after-native'
 Complete-R10SensorGuard $sg;$sgDone=$true
 $liveEnd=$live.Host.End(0,$true)
 Need ($liveEnd.DrainComplete -and $liveEnd.Exited) 'Live kernel log final drain/stop unverified'
 $live=$null
 $stage='done'
 Step 'PASS_NATIVE_VENUS_24 (exact frame content/PTS/EOS + clean, Enforcing same boot). Android MediaCodec remains OFF/unproven.'
 $cam='skipped_pretest_collected'
 [ordered]@{status='PASS_NATIVE_VENUS_24';boot_id=$boot;profile='456';node=$node;camera_after=$cam;android_codec2='OFF_UNPROVEN';candidate_lock_sha256=$expected;motion_exit=$motionCode;sensor_stability='PASS_OBSERVED_WINDOW'}|ConvertTo-Json|Set-Content -LiteralPath (Join-Path $run 'summary.json') -Encoding UTF8
 $finished=$true
} catch {
 Step ("STOP at "+$stage+": "+$_.Exception.Message)
 if($attempted){try{Preserve}catch{Step 'Device unavailable; PC live dmesg retained. Collect pstore after safe MANUAL RAM recovery if needed.'}}
 [ordered]@{status='STOP';stage=$stage;boot_id=$boot;attempted=$attempted;android_codec2='NOT_ENABLED'}|ConvertTo-Json|Set-Content -LiteralPath (Join-Path $run 'summary.json') -Encoding UTF8
} finally {
 if(!$sgDone -and $null -ne $sg){Cancel-R10SensorGuard $sg}
 Stop-Host $live
 foreach($g in $guards){try{$g.Stream.Dispose()}catch{}}
 Step "Local evidence: $run. Marker/modules retained intentionally; no unload, retry, reset, reflash or reboot performed."
}
if(!$finished){exit 1}
exit 0
