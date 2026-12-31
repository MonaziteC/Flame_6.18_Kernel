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
function Start-R10SensorGuard([string]$GuardScript,[string]$GuardDir,[string]$Adb,[string]$Serial,[string]$Release,[string]$Boot,[string]$SystemServerPid,[int]$ObserveSeconds=420){
 Sensor-Need ($ObserveSeconds -ge 360 -and $ObserveSeconds -le 900) 'Invalid observation window'
 Sensor-Need (!(Test-Path -LiteralPath $GuardDir)) 'Guard directory must be new'
 $ps=Join-Path $PSHOME 'powershell.exe'
 $av=@('-NoProfile','-ExecutionPolicy','Bypass','-File',$GuardScript,'-Adb',$Adb,'-Serial',$Serial,'-KernelRelease',$Release,'-OutputDir',$GuardDir,'-ObserveSeconds',[string]$ObserveSeconds,'-ReviewedReadOnly','-Guard')
 $cli=($av|ForEach-Object{Sensor-Quote $_}) -join ' '
 $job=[FlameR10GuardParent.Job]::new($ps,$cli,($GuardDir+'.stdout.txt'),($GuardDir+'.stderr.txt'))
 return [pscustomobject]@{Job=$job;Dir=$GuardDir;Release=$Release;Boot=$Boot;SystemServerPid=$SystemServerPid;ObserveSeconds=$ObserveSeconds}
}
function Assert-GuardState($G,$S,[string]$Wanted='READY'){
 Sensor-Need ($null -ne $S -and $G.Job.Alive) 'Sensor guard absent or exited'
 Sensor-Need ($S.state -ceq $Wanted -and $S.boot -ceq $G.Boot -and $S.release -ceq $G.Release -and $S.system_server.pid -ceq $G.SystemServerPid -and @('_b','b') -ccontains $S.slot) 'Sensor guard state/identity mismatch'
 Sensor-Need (@('OBSERVING','READY') -ccontains $Wanted -and $S.window_complete -is [bool] -and ($S.window_complete -eq ($Wanted -ceq 'READY'))) 'Guard window-complete flag mismatch'
 $age=[DateTimeOffset]::UtcNow.ToUnixTimeMilliseconds()-[long]$S.host_epoch_ms
 Sensor-Need ($age -ge 0 -and $age -le 15000) 'Sensor guard heartbeat stale or host clock changed'
 Sensor-Need ($S.table_sha256 -ceq 'e13bbd34dc14c6645b3168eb2a170f3b7c5a5843bc98d6e8774531c8d81a3cd4') 'Sensor guard static table mismatch'
}
function Wait-R10SensorReady($G){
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
function Pause-R12SensorGuard($G,[ValidateRange(1,2)][int]$Cycle){
 $s=Read-GuardJson (Join-Path $G.Dir 'guard-status.json')
 Sensor-Need ($null -ne $s -and $s.state -ceq 'OBSERVING' -and $G.Job.Alive -and $s.window_complete -eq $false) 'Sensor guard unavailable before manual sleep pause'
 $nonce=[guid]::NewGuid().ToString('N');$stage='after-sleep-'+$Cycle
 New-GuardMarker (Join-Path $G.Dir "guard-sleep-pause-$nonce.json") @{nonce=$nonce;stage=$stage}
 $watch=[Diagnostics.Stopwatch]::StartNew()
 while($watch.ElapsedMilliseconds -lt 38000){
  Sensor-Need $G.Job.Alive 'Sensor guard exited before passive sleep pause'
  $s=Read-GuardJson (Join-Path $G.Dir 'guard-status.json')
  if($null -ne $s){Sensor-Need ($s.state -cne 'STOP') ('Sensor guard STOP: '+$s.reason)}
  $ack=Read-GuardJson (Join-Path $G.Dir "guard-sleep-paused-$nonce.json")
  if($null -ne $ack){
   Sensor-Need ($ack.nonce -ceq $nonce -and $ack.stage -ceq $stage -and $ack.state -ceq 'PAUSED' -and $ack.sleep_pause_nonce -ceq $nonce -and $ack.window_complete -eq $false -and $ack.boot -ceq $G.Boot -and $ack.release -ceq $G.Release -and $ack.system_server.pid -ceq $G.SystemServerPid -and $ack.table_sha256 -ceq 'e13bbd34dc14c6645b3168eb2a170f3b7c5a5843bc98d6e8774531c8d81a3cd4') 'Invalid actual sleep pause proof'
   $age=[DateTimeOffset]::UtcNow.ToUnixTimeMilliseconds()-[long]$ack.host_epoch_ms
   Sensor-Need ($age -ge 0 -and $age -le 15000) 'Stale sleep pause proof'
   # Ack and status use separate atomic writes. Wait for current PAUSED
   # status too; never treat a just-written ack as an already published state.
   if($null -ne $s -and $s.state -ceq 'PAUSED' -and $s.sleep_pause_nonce -ceq $nonce){return [pscustomobject]@{Nonce=$nonce;Stage=$stage}}
  }
  Start-Sleep -Milliseconds 200
 }
 throw 'No fresh pre-sleep sensor proof; no manual hardware attempt'
}
function Resume-R12SensorGuard($G,$Pause){
 $s=Read-GuardJson (Join-Path $G.Dir 'guard-status.json')
 Sensor-Need ($G.Job.Alive -and $null -ne $s -and $s.state -ceq 'PAUSED' -and $s.sleep_pause_nonce -ceq $Pause.Nonce) 'Sensor guard no longer in exact passive sleep pause'
 New-GuardMarker (Join-Path $G.Dir ('guard-sleep-resume-'+$Pause.Nonce+'.json')) @{nonce=$Pause.Nonce;stage=$Pause.Stage}
 $watch=[Diagnostics.Stopwatch]::StartNew()
 while($watch.ElapsedMilliseconds -lt 38000){
  Sensor-Need $G.Job.Alive 'Sensor guard exited during wake revalidation'
  $s=Read-GuardJson (Join-Path $G.Dir 'guard-status.json')
  if($null -ne $s){Sensor-Need ($s.state -cne 'STOP') ('Sensor guard STOP: '+$s.reason)}
  $r=Read-GuardJson (Join-Path $G.Dir ('guard-sleep-resume-response-'+$Pause.Nonce+'.json'))
  if($null -ne $r){
   Sensor-Need ($r.nonce -ceq $Pause.Nonce -and $r.stage -ceq $Pause.Stage -and $r.state -ceq 'OBSERVING' -and $r.sleep_pause_nonce -ceq '' -and [long]$r.pause_ms -ge 0 -and [long]$r.pause_ms -lt 180000 -and @($r.accepted_stages)[-1] -ceq $Pause.Stage) 'Actual postwake nonce/stage mismatch'
   Assert-GuardState $G $r 'OBSERVING'
   if($null -ne $s -and $s.state -ceq 'OBSERVING' -and $s.sleep_pause_nonce -ceq '' -and @($s.accepted_stages)[-1] -ceq $Pause.Stage){return $r}
  }
  Start-Sleep -Milliseconds 200
 }
 throw 'No fresh postwake sensor identity/table; STOP before Venus'
}
function Request-R10SensorStage($G,[ValidateSet('after-sleep-1','after-sleep-2','before-gate','after-gate','after-core','after-decoder','after-native')][string]$Stage){
 $s=Read-GuardJson (Join-Path $G.Dir 'guard-status.json')
 Sensor-Need ($null -ne $s -and $s.state -cne 'STOP') 'Sensor guard STOP before next hardware stage'
 # If a periodic poll is still completing, its heartbeat can be older than
 # 15s; no stage proceeds without the new nonce response and fresh proof.
 Sensor-Need ($G.Job.Alive -and @('OBSERVING','READY') -ccontains $s.state) 'Sensor guard has no fresh observation'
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
   Sensor-Need (@('OBSERVING','READY') -ccontains $r.state) 'Sensor stage state invalid'
   Assert-GuardState $G $r $r.state;return
  }
  Start-Sleep -Milliseconds 200
 }
 throw "No fresh sensor proof for $Stage; no next module operation"
}
function Complete-R10SensorGuard($G){
 New-GuardMarker (Join-Path $G.Dir 'guard-complete.json') @{completed=$true}
 $r=$G.Job.End(38000,$false)
 $s=Read-GuardJson (Join-Path $G.Dir 'guard-status.json')
 $report=Read-GuardJson (Join-Path $G.Dir 'sensor-stability.json') 1048576
 Sensor-Need ($r.Code -eq 0 -and $r.DrainComplete -and $null -ne $s -and $s.state -ceq 'DONE' -and $s.window_complete -eq $true -and $null -ne $report -and $report.status -ceq 'PASS_OBSERVED_SENSOR_STABILITY' -and $report.window_complete -eq $true -and ($report.accepted_stages -join ',') -ceq 'after-sleep-1,after-sleep-2,before-gate,after-gate,after-core,after-decoder,after-native' -and $report.elapsed_ms -ge (1000*$G.ObserveSeconds) -and $report.active_observed_ms -ge (1000*$G.ObserveSeconds) -and $report.passive_sleep_pause_ms -gt 0) 'Final active sensor observation/drain unproven'
}
function Cancel-R10SensorGuard($G){
 if($null -eq $G){return}
 try{
  if($G.Job.Alive -and (Test-Path -LiteralPath $G.Dir -PathType Container)){
   $c=Join-Path $G.Dir 'guard-cancel.json';if(!(Test-Path -LiteralPath $c)){New-GuardMarker $c @{cancelled=$true}}
  }
  [void]$G.Job.End(38000,$false)
 }catch{try{[void]$G.Job.End(0,$true)}catch{}}
}
