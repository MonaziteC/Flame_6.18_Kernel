#requires -Version 5.1
# Source-only parent adapter, dot-source from the final independently reviewed
# one-command R10 Windows wrapper. No code here requests root or loads a module.
# Parent must pin every helper, actual motion binary, and candidate boot/module
# locks and maintain the existing exact gate/core/decoder/real-frame checks.
if(-not ('FlameR10GuardParent.Job' -as [type])){
 Add-Type -TypeDefinition @'
using System;
using System.Diagnostics;
using System.IO;
using System.Text;
using System.Threading;
using System.Threading.Tasks;

namespace FlameR10GuardParent {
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
function Sensor-Need([bool]$Ok,[string]$Why){if(!$Ok){throw $Why}}
function Sensor-Quote([string]$Value){
 if($Value -match '[\x00-\x1f"]'){throw 'Unsafe guard process argument'}
 return '"'+($Value -replace '(\\+)$','$1$1')+'"'
}
function Read-GuardJson([string]$Path,[long]$MaxBytes=8192){
 # Brief same-directory atomic-replace contention is not accepted as evidence.
 for($i=0;$i -lt 4;$i++){
  if(Test-Path -LiteralPath $Path -PathType Leaf){
   try{
    $f=[IO.File]::Open($Path,[IO.FileMode]::Open,[IO.FileAccess]::Read,([IO.FileShare]::ReadWrite -bor [IO.FileShare]::Delete))
    try{
     if($f.Length -lt 2 -or $f.Length -gt $MaxBytes){throw 'Bad guard metadata length'}
     $r=[IO.StreamReader]::new($f,[Text.Encoding]::UTF8,$true,4096,$true)
     try{return ($r.ReadToEnd()|ConvertFrom-Json)}finally{$r.Dispose()}
    }finally{$f.Dispose()}
   }catch{if($i -eq 3){throw}}
  }
  Start-Sleep -Milliseconds 50
 }
 return $null
}
function New-GuardMarker([string]$Path,$Object){
 $tmp=$Path+'.tmp';$f=[IO.File]::Open($tmp,[IO.FileMode]::CreateNew,[IO.FileAccess]::Write,[IO.FileShare]::None)
 try{
  $w=[IO.StreamWriter]::new($f,[Text.UTF8Encoding]::new($false),1024,$true)
  try{$w.WriteLine(($Object|ConvertTo-Json -Compress));$w.Flush()}finally{$w.Dispose()}
 }finally{$f.Dispose()}
 [IO.File]::Move($tmp,$Path)
}

function Get-R16EncoderMask([string]$Text){
 $m=[regex]::Match($Text.Trim(),'^valid=1 raw=(0x[0-9a-f]+|0) admitted=(0x[0-9a-f]+|0) optin=1 ready=1$')
 if(!$m.Success){throw 'R16 actual encoder firmware mask unavailable'}
 $raw=[Convert]::ToUInt64(($m.Groups[1].Value -creplace '^0x',''),16)
 $admitted=[Convert]::ToUInt64(($m.Groups[2].Value -creplace '^0x',''),16)
 if($raw -gt [uint32]::MaxValue -or $admitted -ne ($raw -band 0x2002)){throw 'R16 actual firmware mask inconsistent'}
 return [pscustomobject]@{Raw=$raw;Admitted=$admitted}
}
function New-R16SensorPlan([string]$Mode,[switch]$MaskBound,[uint64]$Raw=0,[uint64]$Admitted=0){
 if($Mode -cnotmatch '^S(?:A)?(?:D)?(?:E)?(?:P)?$' -or (($Mode.Contains('E') -or $Mode.Contains('P')) -and !$Mode.Contains('D'))){throw 'Invalid R16 reviewed stage selection'}
 if(!$Mode.Contains('E') -and ($MaskBound -or $Raw -ne 0 -or $Admitted -ne 0)){throw 'Unexpected encoder plan binding'}
 if($MaskBound -and ($Raw -gt [uint32]::MaxValue -or $Admitted -ne ($Raw -band 0x2002))){throw 'Bad R16 encoder plan mask'}
 if(!$MaskBound -and ($Raw -ne 0 -or $Admitted -ne 0)){throw 'Unbound R16 encoder plan supplied a mask'}
 $ss=@()
 if($Mode.Contains('A')){$ss+=@('before-airbrush','after-airbrush')}
 if($Mode.Contains('D')){
  $ss+=@('before-gate','after-gate','after-core')
  if(!$Mode.Contains('E') -or $MaskBound){
   $ss+=@('after-decoder','before-native-decoder','after-native-decoder')
   if($Mode.Contains('E') -and $Admitted -ne 0){
    $ss+=@('before-encoder-load','after-encoder-load')
    foreach($codec in @('avc','hevc')){
     $bit=if($codec -ceq 'avc'){2}else{8192}
     if($Admitted -band $bit){foreach($size in @('640x480','1280x720')){$ss+=@("before-encoder-$codec-$size","after-encoder-$codec-$size")}}
    }
   }
   if($Mode.Contains('P')){$ss+=@('before-public-enable','after-public-enable','before-public-app','after-public-app')}
  }
 }
 return [pscustomobject]@{Mode=$Mode;Bound=(!$Mode.Contains('E') -or [bool]$MaskBound);MaskBound=[bool]$MaskBound;Raw=$Raw;Admitted=$Admitted;Stages=@($ss)}
}
function Test-R16PlanPrefix([string[]]$Accepted,[string[]]$Planned){
 if($Accepted.Count -gt $Planned.Count){return $false}
 for($i=0;$i -lt $Accepted.Count;$i++){if($Accepted[$i] -cne $Planned[$i]){return $false}}
 return $true
}

function Start-R16SensorGuard([string]$GuardScript,[string]$GuardDir,[string]$Adb,[string]$Serial,[string]$Release,[string]$Boot,[string]$SystemServerPid,[long]$SystemStart,[string]$PlanMode,[int]$ObserveSeconds=420){
 $p=New-R16SensorPlan $PlanMode
 Sensor-Need ($ObserveSeconds -ge 360 -and $ObserveSeconds -le 900) 'Invalid observation window'
 Sensor-Need (!(Test-Path -LiteralPath $GuardDir)) 'Guard directory must be new'
 $ps=Join-Path $PSHOME 'powershell.exe'
 $av=@('-NoProfile','-ExecutionPolicy','Bypass','-File',$GuardScript,'-Adb',$Adb,'-Serial',$Serial,'-KernelRelease',$Release,'-OutputDir',$GuardDir,'-ObserveSeconds',[string]$ObserveSeconds,'-PlanMode',$PlanMode,'-ReviewedReadOnly','-Guard')
 $cli=($av|ForEach-Object{Sensor-Quote $_}) -join ' '
 $job=[FlameR10GuardParent.Job]::new($ps,$cli,($GuardDir+'.stdout.txt'),($GuardDir+'.stderr.txt'))
 return [pscustomobject]@{Job=$job;Dir=$GuardDir;Release=$Release;Boot=$Boot;SystemServerPid=$SystemServerPid;SystemStart=$SystemStart;ObserveSeconds=$ObserveSeconds;PlanMode=$PlanMode;Accepted=@();ActualMask=$null}
}
function Assert-R16GuardPlan($G,$S){
 Sensor-Need ($S.plan_mode -ceq $G.PlanMode -and $S.plan_bound -is [bool] -and $S.encoder_mask_bound -is [bool]) 'R16 guard plan metadata mismatch'
 $p=New-R16SensorPlan $G.PlanMode -MaskBound:$S.encoder_mask_bound -Raw ([uint64]$S.encoder_raw) -Admitted ([uint64]$S.encoder_admitted)
 Sensor-Need ($p.Bound -eq $S.plan_bound -and ($p.Stages -join ',') -ceq (@($S.planned_stages) -join ',') -and (Test-R16PlanPrefix @($S.accepted_stages) @($p.Stages))) 'R16 guard planned/accepted stage mismatch'
 if($null -ne $G.ActualMask){Sensor-Need ($S.encoder_mask_bound -and [uint64]$S.encoder_raw -eq $G.ActualMask.Raw -and [uint64]$S.encoder_admitted -eq $G.ActualMask.Admitted) 'R16 guard independent firmware mask changed'}
 return $p
}
function Assert-GuardState($G,$S,[string]$Wanted='READY'){
 Sensor-Need ($null -ne $S -and $G.Job.Alive) 'Sensor guard absent or exited'
 Sensor-Need ($S.state -ceq $Wanted -and $S.boot -ceq $G.Boot -and $S.release -ceq $G.Release -and $S.system_server.pid -ceq $G.SystemServerPid -and [long]$S.system_server.start_ticks -eq $G.SystemStart -and @('_b','b') -ccontains $S.slot) 'Sensor guard state/identity mismatch'
 Sensor-Need (@('OBSERVING','READY') -ccontains $Wanted -and $S.window_complete -is [bool] -and ($S.window_complete -eq ($Wanted -ceq 'READY'))) 'Guard window-complete flag mismatch'
 $age=[DateTimeOffset]::UtcNow.ToUnixTimeMilliseconds()-[long]$S.host_epoch_ms
 Sensor-Need ($age -ge 0 -and $age -le 15000) 'Sensor guard heartbeat stale or host clock changed'
 Sensor-Need ($S.table_sha256 -ceq 'e13bbd34dc14c6645b3168eb2a170f3b7c5a5843bc98d6e8774531c8d81a3cd4') 'Sensor guard static table mismatch'
 [void](Assert-R16GuardPlan $G $S)
 if($Wanted -ceq 'READY'){Sensor-Need ([long]$S.active_observed_ms -ge (1000*$G.ObserveSeconds)) 'R16 passive stability evidence too short'}
}
function Wait-R16SensorReady($G){
 $watch=[Diagnostics.Stopwatch]::StartNew();$last=0
 while($watch.ElapsedMilliseconds -lt 1000*($G.ObserveSeconds+90)){
  Sensor-Need $G.Job.Alive 'Sensor guard stopped before stability window'
  $s=Read-GuardJson (Join-Path $G.Dir 'guard-status.json')
  if($null -ne $s){
   Sensor-Need ($s.state -cne 'STOP') ("Sensor stability STOP: "+$s.reason)
   if($s.state -ceq 'READY'){Assert-GuardState $G $s;return}
   Sensor-Need ($s.state -ceq 'OBSERVING') 'Unexpected guard state'
  }
  $now=[DateTimeOffset]::UtcNow.ToUnixTimeSeconds()
  if($now-$last -ge 60){Write-Host 'Passive sensor stability observation running. No new root or module operation.';$last=$now}
  Start-Sleep -Seconds 2
 }
 throw 'Sensor stability window timed out; no module action'
}
function Request-R16SensorStage($G,[ValidatePattern('^[a-z0-9-]{3,80}$')][string]$Stage){
 $s=Read-GuardJson (Join-Path $G.Dir 'guard-status.json')
 Sensor-Need ($null -ne $s -and $s.state -cne 'STOP') 'Sensor guard STOP before next hardware stage'
 # If a periodic poll is still completing, its heartbeat can be older than
 # 15s; no stage proceeds without the new nonce response and fresh proof.
 Sensor-Need ($G.Job.Alive -and $s.state -ceq 'READY') 'R16 passive stability must complete before physical work'
 Sensor-Need ($s.boot -ceq $G.Boot -and $s.release -ceq $G.Release -and $s.system_server.pid -ceq $G.SystemServerPid -and [long]$s.system_server.start_ticks -eq $G.SystemStart -and $s.window_complete -eq $true -and [long]$s.active_observed_ms -ge (1000*$G.ObserveSeconds)) 'R16 prior guard identity/stability mismatch'
 $p=Assert-R16GuardPlan $G $s
 Sensor-Need (($G.Accepted -join ',') -ceq (@($s.accepted_stages) -join ',') -and $G.Accepted.Count -lt $p.Stages.Count -and $Stage -ceq $p.Stages[$G.Accepted.Count]) 'R16 parent stage is not next reviewed stage' 
 $nonce=[guid]::NewGuid().ToString('N')
 New-GuardMarker (Join-Path $G.Dir "guard-request-$nonce.json") @{nonce=$nonce;stage=$Stage}
 $watch=[Diagnostics.Stopwatch]::StartNew()
 while($watch.ElapsedMilliseconds -lt 38000){
  Sensor-Need $G.Job.Alive ("Sensor guard exited at "+$Stage)
  $s=Read-GuardJson (Join-Path $G.Dir 'guard-status.json')
  if($null -ne $s){Sensor-Need ($s.state -cne 'STOP') ("Sensor guard STOP: "+$s.reason)}
  $r=Read-GuardJson (Join-Path $G.Dir "guard-response-$nonce.json")
  if($null -ne $r){
   Sensor-Need ($r.nonce -ceq $nonce -and $r.stage -ceq $Stage) 'Sensor guard nonce/stage mismatch'
   Sensor-Need ($r.state -ceq 'READY') 'R16 stage requires actual completed stability'
   Assert-GuardState $G $r 'READY'
   $next=@($G.Accepted)+@($Stage)
   Sensor-Need (($next -join ',') -ceq (@($r.accepted_stages) -join ',')) 'R16 guard did not accept exact next stage'
   if($Stage -ceq 'after-core' -and $G.PlanMode.Contains('E')){
    # The same parent’s actual device transport independently reads this
    # mask, rather than trusting the guard status alone.
    $actual=Get-R16EncoderMask (S 'cat /sys/bus/platform/devices/aa00000.video-codec/flame_encoder_fw' 'R16 parent actual firmware admission')
    Sensor-Need ($r.encoder_mask_bound -and [uint64]$r.encoder_raw -eq $actual.Raw -and [uint64]$r.encoder_admitted -eq $actual.Admitted) 'R16 parent/guard actual firmware mask disagreement'
    $G.ActualMask=$actual
   }
   $G.Accepted=@($next);return
  }
  Start-Sleep -Milliseconds 200
 }
 throw "No fresh sensor proof for $Stage; no next module operation"
}
function Complete-R16SensorGuard($G){
 $before=Read-GuardJson (Join-Path $G.Dir 'guard-status.json');Sensor-Need ($null -ne $before -and $G.Job.Alive -and $before.state -ceq 'READY' -and $before.boot -ceq $G.Boot -and $before.release -ceq $G.Release -and $before.system_server.pid -ceq $G.SystemServerPid -and [long]$before.system_server.start_ticks -eq $G.SystemStart -and $before.window_complete -eq $true) 'R16 guard identity changed before finalizing';$p=Assert-R16GuardPlan $G $before
 Sensor-Need ($p.Bound -and ($G.Accepted -join ',') -ceq ($p.Stages -join ',') -and ($G.Accepted -join ',') -ceq (@($before.accepted_stages) -join ',')) 'R16 parent stages incomplete'
 New-GuardMarker (Join-Path $G.Dir 'guard-complete.json') @{completed=$true}
 $r=$G.Job.End(38000,$false)
 $s=Read-GuardJson (Join-Path $G.Dir 'guard-status.json')
 $report=Read-GuardJson (Join-Path $G.Dir 'sensor-stability.json') 1048576
 Sensor-Need ($r.Code -eq 0 -and $r.DrainComplete -and $null -ne $s -and $s.state -ceq 'DONE' -and $s.window_complete -eq $true -and $null -ne $report -and $report.status -ceq 'PASS_OBSERVED_SENSOR_STABILITY' -and $report.window_complete -eq $true -and ($report.accepted_stages -join ',') -ceq ($p.Stages -join ',') -and ($report.planned_stages -join ',') -ceq ($p.Stages -join ',') -and $report.plan_mode -ceq $G.PlanMode -and $report.plan_bound -eq $true -and $report.elapsed_ms -ge (1000*$G.ObserveSeconds) -and $report.active_observed_ms -ge (1000*$G.ObserveSeconds) -and $report.passive_sleep_pause_ms -eq 0) 'Final active sensor observation/drain unproven'
}
function Cancel-R16SensorGuard($G){
 if($null -eq $G){return}
 try{
  if($G.Job.Alive -and (Test-Path -LiteralPath $G.Dir -PathType Container)){
   $c=Join-Path $G.Dir 'guard-cancel.json';if(!(Test-Path -LiteralPath $c)){New-GuardMarker $c @{cancelled=$true}}
  }
  [void]$G.Job.End(38000,$false)
 }catch{try{[void]$G.Job.End(0,$true)}catch{}}
}
