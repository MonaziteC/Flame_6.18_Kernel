#requires -Version 5.1
# Read-only sensor stability observer. No adb root/unroot, service restart,
# sensor registration, push, module load, policy change or phone writes.
[CmdletBinding(DefaultParameterSetName='Run')]
param(
 [Parameter(Mandatory=$true,ParameterSetName='Run')][string]$Adb,
 [Parameter(Mandatory=$true,ParameterSetName='Run')][ValidatePattern('^[A-Za-z0-9_.:-]{1,100}$')][string]$Serial,
 [Parameter(Mandatory=$true,ParameterSetName='Run')][ValidatePattern('^[A-Za-z0-9._+-]{1,140}$')][string]$KernelRelease,
 [Parameter(Mandatory=$true,ParameterSetName='Run')][string]$OutputDir,
 [Parameter(ParameterSetName='Run')][ValidateRange(360,900)][int]$ObserveSeconds=420,
 [Parameter(ParameterSetName='Run')][switch]$Guard,
 [Parameter(ParameterSetName='Run')][ValidatePattern('^S(?:A)?(?:D)?(?:E)?(?:P)?$')][string]$PlanMode='S',
 [Parameter(ParameterSetName='Run')][switch]$ReviewedReadOnly,
 [Parameter(ParameterSetName='SelfTest')][switch]$SelfTest
)
$ErrorActionPreference='Stop';Set-StrictMode -Version Latest
if(-not ('FlameR10SensorHost.Live' -as [type])){
 Add-Type -TypeDefinition @'
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading;
using System.Threading.Tasks;

namespace FlameR10SensorHost {
    public static class Native {
        public static Process Start(string exe, string args) {
            Process p = new Process();
            try {
                p.StartInfo = new ProcessStartInfo(exe, args);
                p.StartInfo.UseShellExecute=false;
                p.StartInfo.CreateNoWindow=true;
                p.StartInfo.RedirectStandardInput=true;
                p.StartInfo.RedirectStandardOutput=true;
                p.StartInfo.RedirectStandardError=true;
                p.StartInfo.EnvironmentVariables.Remove("ANDROID_SERIAL");
                if(!p.Start()) throw new IOException("local child did not start");
                p.StandardInput.Close(); return p;
            } catch {
                try { if(!p.HasExited) p.Kill(); } catch {}
                p.Dispose(); throw;
            }
        }
        public static Task<bool> Pump(Func<bool> f) {
            return Task.Factory.StartNew(f,CancellationToken.None,TaskCreationOptions.LongRunning,TaskScheduler.Default);
        }
        public static bool Drain(Task<bool> o,Task<bool> e,int ms) {
            try {return Task.WaitAll(new Task[]{o,e},ms)&&o.Result&&e.Result;}
            catch {return false;}
        }
        public static bool KillOnlyHost(Process p) {
            try {if(!p.HasExited)p.Kill();return p.WaitForExit(3000);}catch{return false;}
        }
    }
    public sealed class ReadResult {
        public int Code,ActualExitCode=-1;public bool Drain,Truncated,Timeout;
        public long OutBytes,ErrBytes;public string Output;
    }
    public sealed class Prefix {
        readonly byte[] b;int n;long total;
        readonly object gate=new object();
        public Prefix(int cap){if(cap<512||cap>1048576)throw new ArgumentException("bounded cap");b=new byte[cap];}
        public bool Read(Stream stream) {
            try {
                byte[] x=new byte[4096];int count;
                while((count=stream.Read(x,0,x.Length))>0)lock(gate){
                    total+=count;int toCopy=Math.Min(count,b.Length-n);
                    if(toCopy>0){Buffer.BlockCopy(x,0,b,n,toCopy);n+=toCopy;}
                }
                return true;
            }catch{return false;}
        }
        public long Total{get{lock(gate)return total;}}
        public bool Truncated{get{lock(gate)return total>b.Length;}}
        public string Text{get{lock(gate)return Encoding.UTF8.GetString(b,0,n);}}
    }
    public static class ReadOnly {
        public static ReadResult Run(string exe,string args,int cap,int millis) {
            if(millis<=0||millis>20000)throw new ArgumentException("bounded timeout");
            Process p=Native.Start(exe,args);
            Stream os=p.StandardOutput.BaseStream,es=p.StandardError.BaseStream;
            Prefix o=new Prefix(cap),e=new Prefix(4096);
            Task<bool> ot=Native.Pump(()=>o.Read(os)),et=Native.Pump(()=>e.Read(es));
            ReadResult r=new ReadResult();bool exited=false,exitValid=false;
            try {
                try{exited=p.WaitForExit(millis);}catch{}
                if(!exited){r.Timeout=true;exited=Native.KillOnlyHost(p);}
                if(exited)try{r.ActualExitCode=p.ExitCode;exitValid=true;}catch{}
                r.Drain=Native.Drain(ot,et,4000);
                r.Truncated=o.Truncated;r.OutBytes=o.Total;r.ErrBytes=e.Total;r.Output=o.Text;
                r.Code=r.Timeout?124:(!exited||!exitValid||!r.Drain||r.Truncated?125:r.ActualExitCode);
                return r;
            } finally {
                try{if(!p.HasExited)Native.KillOnlyHost(p);}catch{}
                try{os.Dispose();}catch{}try{es.Dispose();}catch{}p.Dispose();
            }
        }
    }
    public sealed class LiveStatus{
        public string Kind,Error;public long Lines,ErrBytes;
        public bool Alive,Closed,WasAliveAtStop;
        public Dictionary<string,long> Counts;
        public string[] First,Last;
    }
    public sealed class Live {
        readonly Process process;readonly Stream os,es;
        readonly Task<bool> ot,et;readonly object gate=new object();
        readonly string kind,slpi;long seen,errBytes;string error;
        readonly Dictionary<string,long> counts=new Dictionary<string,long>();
        readonly List<string> first=new List<string>();readonly Queue<string> last=new Queue<string>();
        bool stopped,closed,wasAlive;
        static readonly Regex ash=new Regex(@"Watchdog timed out during .*forcing SLPI SSR|Forcing SLPI crash with reason code|WatchdogWaiter::WatchdogWaiter|\bASH\s*:.*(?:5 seconds until crash|Error sending force crash req)",RegexOptions.IgnoreCase);
        static readonly Regex handle=new Regex(@"Sensor handles changed, cannot re-enable sensors|Sensor list size changed from \d+ to \d+|Sensor .* not equivalent to previous version|Sensor .* \(handle -?\d+\) did not exist before",RegexOptions.IgnoreCase);
        static readonly Regex reconnect=new Regex(@"SensorDevice::reconnect\(|SensorService::handleDeviceReconnection\(|(?:sensor|HalProxy).{0,80}(?:HAL died|HAL death|halDied|serviceDied|HAL disconnected|HAL reconnect(?:ing|ed))",RegexOptions.IgnoreCase);
        static readonly Regex native=new Regex(@"(?:\bCmdline:|\bExecutable:|Fatal signal)\s*.*(?:android\.hardware\.sensors@2\.0-service\.multihal|sensors@2\.0-ser\b)|\bname:\s*SensorService\s*>>>\s*system_server\s*<<<",RegexOptions.IgnoreCase);
        static readonly Regex kscope=new Regex(@"\b(?:slpi|sdsp|flame_ssc|flame-sensor)\b",RegexOptions.IgnoreCase);
        static readonly Regex kssr=new Regex(@"crash(?:ed| detected)|fatal|forc(?:e|ing).{0,60}SSR|SSR.{0,60}(?:restart|recover|crash|fatal|shutdown|down)|subsystem restart(?:ing|ed| request)|recover(?:ing|ed|y started)|remote processor .* stopped|shutdown (?:request|complete)|watchdog.{0,30}(?:bite|timeout|timed out)|PDR.*(?:down|restart)",RegexOptions.IgnoreCase);
        static readonly Regex kfatal=new Regex(@"kernel panic|watchdog.{0,80}(?:bite|fatal)|BUG:\s*unable to handle kernel",RegexOptions.IgnoreCase);
        public static string Classify(string line,string kind,string slpi){
            if(kind=="kernel"){
                bool scoped=kscope.IsMatch(line)||(!String.IsNullOrEmpty(slpi)&&Regex.IsMatch(line,@"\b"+Regex.Escape(slpi)+@"\b"));
                if(scoped&&kssr.IsMatch(line))return "slpi_ssr_or_recovery";
                if(kfatal.IsMatch(line))return "kernel_fatal";
                return null;
            }
            if(ash.IsMatch(line))return "ash_watchdog_ssr";
            if(handle.IsMatch(line))return "handle_equivalence";
            if(reconnect.IsMatch(line))return "sensor_hal_reconnect";
            if(native.IsMatch(line))return "multihal_native_crash";
            return null;
        }
        public Live(string exe,string args,string name,string rp){
            kind=name;slpi=rp;process=Native.Start(exe,args);
            os=process.StandardOutput.BaseStream;es=process.StandardError.BaseStream;
            ot=Native.Pump(()=>ReadOut());et=Native.Pump(()=>ReadErr());
        }
        bool ReadErr(){
            try{byte[] b=new byte[4096];int n;while((n=es.Read(b,0,b.Length))>0)lock(gate)errBytes+=n;return true;}
            catch{lock(gate)error="stderr";return false;}
        }
        void Line(byte[] buf,int n){
            string line=Encoding.UTF8.GetString(buf,0,n).Trim();
            string code=Classify(line,kind,slpi);
            lock(gate){
                seen++;
                if(code==null)return;
                long v=0;counts.TryGetValue(code,out v);counts[code]=v+1;
                string text=code+": "+(line.Length>420?line.Substring(0,420):line);
                if(first.Count<12)first.Add(text);
                else{if(last.Count>=60)last.Dequeue();last.Enqueue(text);}
            }
        }
        bool ReadOut(){
            byte[] chunk=new byte[4096],line=new byte[8192];int used=0,n;bool overflow=false;
            try{
                while((n=os.Read(chunk,0,chunk.Length))>0){
                    for(int i=0;i<n;i++){
                        byte b=chunk[i];
                        if(b==10){if(!overflow)Line(line,used);used=0;overflow=false;}
                        else if(!overflow){if(used==line.Length){overflow=true;lock(gate)error="oversize_line";}else line[used++]=b;}
                    }
                }
                if(used>0&&!overflow)Line(line,used);
                return true;
            }catch{lock(gate)error="stdout";return false;}
        }
        public LiveStatus Snapshot(){
            lock(gate){
                bool alive=false;
                if(!stopped)try{alive=!process.HasExited&&!ot.IsCompleted;}catch{}
                return new LiveStatus{Kind=kind,Error=error,Lines=seen,ErrBytes=errBytes,Alive=alive,Closed=closed,
                    WasAliveAtStop=wasAlive,Counts=new Dictionary<string,long>(counts),First=first.ToArray(),Last=last.ToArray()};
            }
        }
        public LiveStatus Stop(){
            if(stopped)return Snapshot();
            wasAlive=Snapshot().Alive;
            bool exited=Native.KillOnlyHost(process);
            closed=exited&&Native.Drain(ot,et,4000);
            try{os.Dispose();}catch{}try{es.Dispose();}catch{}process.Dispose();
            stopped=true;return Snapshot();
        }
    }
}
'@ -Language CSharp
}
$referenceSHA='e13bbd34dc14c6645b3168eb2a170f3b7c5a5843bc98d6e8774531c8d81a3cd4'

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

$script:plan=New-R16SensorPlan $PlanMode
$script:stages=@($script:plan.Stages)
$monitors=@();$samples=New-Object 'System.Collections.Generic.List[object]'
$base=$null;$baselineTable=$null;$delta=$null;$accepted=@();$doneNonces=@{};$script:windowComplete=$false;$script:sleepPauseNonce='';$script:pausedTotalMs=0L;$script:activeObservedMs=0L;$donePauseNonces=@{}
$clock=[Diagnostics.Stopwatch]::StartNew()
function Need([bool]$Ok,[string]$Why){if(!$Ok){throw $Why}}
function Quote([string]$V){
 if($V -match '[\x00-\x1f"]'){throw 'Unsafe fixed host process argument'}
 return '"'+($V -replace '(\\+)$','$1$1')+'"'
}
function Adb-Args([string[]]$Argv){return ((@('-s',$Serial)+$Argv|ForEach-Object{Quote $_}) -join ' ')}
function Read-Adb([string[]]$Argv,[string]$Label,[int]$Cap=32768,[int]$Ms=10000){
 # All call sites use bounded capacities >=512, no obsolete blank ExitCode adapter.
 $r=[FlameR10SensorHost.ReadOnly]::Run($Adb,(Adb-Args $Argv),[Math]::Max(512,$Cap),$Ms)
 Need ($r.Code -eq 0 -and $r.Drain -and !$r.Truncated -and $r.ErrBytes -eq 0) "READ_ONLY_ADB_UNPROVEN $Label rc=$($r.Code) actual=$($r.ActualExitCode) drain=$($r.Drain) overflow=$($r.Truncated)"
 return [string]$r.Output
}
function Get-Shell([string]$Cmd,[string]$Label,[int]$Cap=32768,[int]$Ms=10000){return (Read-Adb @('shell',$Cmd) $Label $Cap $Ms)}
function Get-StartTicks([string]$Stat,[string]$ProcId){
 $a=$Stat.IndexOf('(');$b=$Stat.LastIndexOf(')')
 Need ($a -gt 0 -and $b -gt $a -and $Stat.Substring(0,$a).Trim() -ceq $ProcId) 'PROC_STAT_PID_MISMATCH'
 $fields=@($Stat.Substring($b+1).Trim() -split '\s+')
 Need ($fields.Count -ge 20 -and $fields[0] -cmatch '^[A-Za-z]$' -and @('Z','X','x') -cnotcontains $fields[0] -and $fields[19] -match '^[1-9][0-9]{0,18}$') 'PROC_STARTTIME_UNPROVEN'
 return [long]$fields[19]
}
function Parse-Identity([string]$Text,[string]$Expected){
 $kv=@{};$rp=@{}
 foreach($l in ($Text -split '\r?\n')){
  if(!$l.Trim()){continue};$i=$l.IndexOf('=')
  Need ($i -gt 0) 'BAD_IDENTITY_LINE';$k=$l.Substring(0,$i);$v=$l.Substring($i+1).Trim()
  if($k -ceq 'RP'){
   $x=@($v -split ':');Need ($x.Count -eq 3 -and $x[0] -cmatch '^remoteproc[0-9]+$') 'BAD_REMOTEPROC_ROW'
   Need (!$rp.ContainsKey($x[1])) 'DUP_REMOTEPROC'
   $rp[$x[1]]=[ordered]@{id=$x[0];state=$x[2]}
  }else{Need (!$kv.ContainsKey($k)) 'DUP_IDENTITY_FIELD';$kv[$k]=$v}
 }
 foreach($k in @('BOOT','RELEASE','UPTIME','BOARD','SLOT','ENFORCING','BOOT_COMPLETED','UID','SYS_PID','SYS_STAT')){Need ($kv.ContainsKey($k)) "INCOMPLETE_IDENTITY_FIELD $k"}
 Need ($kv.BOOT -cmatch '^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$') 'INVALID_BOOT_ID'
 Need ($kv.RELEASE -ceq $Expected -and $kv.BOARD -ceq 'flame' -and @('b','_b') -ccontains $kv.SLOT) 'WRONG_KERNEL_BOARD_SLOT'
 Need ($kv.ENFORCING -ceq 'Enforcing' -and $kv.BOOT_COMPLETED -ceq '1' -and @('0','2000') -ccontains $kv.UID) 'UNSTABLE_ANDROID_OR_POLICY'
 Need ($kv.SYS_PID -cmatch '^[1-9][0-9]{0,9}$') 'SYSTEM_SERVER_PID_UNPROVEN'
 $procs=[ordered]@{system_server=[ordered]@{pid=$kv.SYS_PID;start_ticks=(Get-StartTicks $kv.SYS_STAT $kv.SYS_PID)}}
 foreach($k in @('HAL','LISTENER','QTI')){
  $a=[string]$kv[$k+'_INITPID'];$b=[string]$kv[$k+'_PIDOF']
  Need ($kv[$k+'_STATE'] -ceq 'running') "SERVICE_NOT_RUNNING $k"
  Need (($a -or $b) -and (!$a -or $a -cmatch '^[1-9][0-9]{0,9}$') -and (!$b -or $b -cmatch '^[1-9][0-9]{0,9}$') -and (!$a -or !$b -or $a -ceq $b)) "SERVICE_PID_UNPROVEN_OR_RACE $k"
  $p=if($a){$a}else{$b};$stat=[string]$kv[$k+'_STAT']
  Need ($stat -and $stat -cne 'UNREADABLE') "PROC_STARTTIME_UNPROVEN $k"
  $procs[$k.ToLowerInvariant()]=[ordered]@{pid=$p;start_ticks=(Get-StartTicks $stat $p)}
 }
 Need ($rp.Count -eq 4) 'FOUR_REMOTEPROCS_UNPROVEN';$sorted=[ordered]@{}
 foreach($k in @('adsp','cdsp','modem','slpi')){
  Need ($rp.ContainsKey($k) -and $rp[$k].state -ceq 'running') "REMOTEPROC_NOT_RUNNING $k";$sorted[$k]=$rp[$k]
 }
 Need (@($sorted.Values|ForEach-Object{$_.id}|Sort-Object -Unique).Count -eq 4) 'DUP_REMOTEPROC_INDEX'
 foreach($k in @('REGISTRY_READY','LISTENER_REGISTERED','SSC_READY')){Need ($kv['SSC_'+$k] -ceq '1') "SSC_GATE_NOT_READY $k"}
 Need ($kv.SSC_SUID_OBSERVED -ceq 'ready:r=ok,a=ok,g=ok') 'SSC_SUID_NOT_READY'
 $up=[double]::Parse(($kv.UPTIME -split '\s+')[0],[Globalization.CultureInfo]::InvariantCulture)
 Need ($up -gt 0 -and $up -lt 1e9) 'BAD_UPTIME'
 return [ordered]@{boot=$kv.BOOT;release=$kv.RELEASE;uid=$kv.UID;slot=$kv.SLOT;uptime=$up;procs=$procs;remoteprocs=$sorted;ssc=$true}
}
function Identity-Command {
 # No caller-supplied shell token; all process/property names fixed.
 $cmd=@('printf BOOT=; cat /proc/sys/kernel/random/boot_id','printf RELEASE=; uname -r','printf UPTIME=; cat /proc/uptime','printf BOARD=; getprop ro.product.vendor.device','printf SLOT=; getprop ro.boot.slot_suffix','printf ENFORCING=; getenforce','printf BOOT_COMPLETED=; getprop sys.boot_completed','printf UID=; id -u','printf SYS_PID=; pidof system_server || echo')
 # Single-quoted literal shell text; no Windows process-argument double quotes.
 $cmd+=@('p=$(pidof system_server); case $p in ''''|*[!0-9]*) ;; *) printf SYS_STAT=; cat /proc/$p/stat 2>/dev/null || echo UNREADABLE;; esac')
 foreach($x in @(@('HAL','vendor.sensors-hal-2-0-multihal','android.hardware.sensors@2.0-service.multihal'),@('LISTENER','vendor.sensors','flame_sscrpcd'),@('QTI','vendor.sensors.qti','sensors.qti'))){
  $u=$x[0];$svc=$x[1];$proc=$x[2]
  $cmd+=@("printf ${u}_STATE=; getprop init.svc.$svc","printf ${u}_INITPID=; getprop init.svc_debug_pid.$svc","printf ${u}_PIDOF=; pidof $proc || echo")
  $cmd+=('i=$(getprop init.svc_debug_pid.{0}); p=$(pidof {1}); case $i in '''') ;; *) p=$i;; esac; case $p in ''''|*[!0-9]*) ;; *) printf {2}_STAT=; cat /proc/$p/stat 2>/dev/null || echo UNREADABLE;; esac' -f $svc,$proc,$u)
 }
 foreach($k in @('registry_ready','listener_registered','ssc_ready','suid_observed')){$cmd+=("printf SSC_"+$k.ToUpperInvariant()+"=; getprop vendor.flame.sensor.$k")}
 $cmd+=('for r in /sys/class/remoteproc/remoteproc*; do [ -r $r/name ] && [ -r $r/state ] || continue; echo RP=${r##*/}:$(cat $r/name):$(cat $r/state); done')
 return ($cmd -join '; ')
}
function Identity {return (Parse-Identity (Get-Shell (Identity-Command) 'identity') $KernelRelease)}
function Same-Identity($A,$B){
 foreach($k in @('boot','release','uid','slot','ssc','procs','remoteprocs')){
  $x=$A[$k]|ConvertTo-Json -Compress -Depth 8;$y=$B[$k]|ConvertTo-Json -Compress -Depth 8
  Need ($x -ceq $y) "IDENTITY_CHANGED $k"
 }
 Need ($B.uptime -ge $A.uptime) 'UPTIME_REGRESSED'
}
function Norm([string]$S){return (($S.Trim()) -replace '\s+',' ')}
function Parse-Table([string]$Text){
 $hw=-1;$begun=$false;$ended=$false;$rows=@{};$cur=$null
 $rowRE='^\s*0x([0-9a-fA-F]{8})\)\s*(.*?)\s*\|\s*(.*?)\s*\|\s*ver:\s*(-?\d+)\s*\|\s*type:\s*(.*?)\((-?\d+)\)\s*\|\s*perm:\s*(.*?)\s*\|\s*flags:\s*0x([0-9a-fA-F]{8})\s*$'
 foreach($l in ($Text -split '\r?\n')){
  if(!$begun){
   $m=[regex]::Match($l,'\bTotal\s+(\d+)\s+h/w sensors,');if($m.Success){Need ($hw -eq -1) 'DUP_HW_COUNT';$hw=[int]$m.Groups[1].Value}
   if($l.Trim() -ceq 'Sensor List:'){$begun=$true};continue
  }
  if($l.Trim() -ceq 'Fusion States:'){$ended=$true;break}
  if(!$l.Trim()){continue}
  $m=[regex]::Match($l,$rowRE)
  if($m.Success){
   $h=$m.Groups[1].Value.ToLowerInvariant();Need (!$rows.ContainsKey($h)) "DUPLICATE_SENSOR_HANDLE $h"
   $cur=[ordered]@{handle=$h;name=(Norm $m.Groups[2].Value);vendor=(Norm $m.Groups[3].Value);version=[int]$m.Groups[4].Value;type=(Norm $m.Groups[5].Value);type_num=[int]$m.Groups[6].Value;permission=(Norm $m.Groups[7].Value);flags=$m.Groups[8].Value.ToLowerInvariant();details=@()}
   Need ($cur.name -and $cur.vendor -and $cur.type) 'MALFORMED_SENSOR_ROW'
   $rows[$h]=$cur;continue
  }
  Need ($null -ne $cur -and $l[0] -match '\s') 'BAD_STATIC_SENSOR_ROW'
  $d=Norm $l;Need ($d -cmatch '^(?:continuous|on-change|one-shot|special-trigger)\s*\||^highest rate level\s*=') 'UNKNOWN_STATIC_SENSOR_DETAIL'
  $cur.details+=@($d)
 }
 Need ($hw -ge 0 -and $begun -and $ended -and $rows.Count -gt 0) 'TRUNCATED_SENSOR_TABLE'
 $canon=@([string]$hw);$sorted=[ordered]@{}
 foreach($h in ($rows.Keys|Sort-Object)){
  $d=$rows[$h];Need ($d.details.Count -ge 1 -and $d.details.Count -le 2) 'INCOMPLETE_STATIC_SENSOR_DETAILS'
  $v=@($d.handle,$d.name,$d.vendor,[string]$d.version,$d.type,[string]$d.type_num,$d.permission,$d.flags)+@($d.details)
  $line=$v -join [char]31;$canon+=@($line);$sorted[$h]=$line
 }
 $sha=[Security.Cryptography.SHA256]::Create()
 try{$hash=[BitConverter]::ToString($sha.ComputeHash([Text.Encoding]::UTF8.GetBytes(($canon -join [char]10)))).Replace('-','').ToLowerInvariant()}finally{$sha.Dispose()}
 return [ordered]@{hardware=$hw;count=$rows.Count;rows=$rows;canonical=$sorted;sha256=$hash}
}
function Require-R7($T){
 Need ($T.hardware -eq 37 -and $T.count -eq 45) "REVIEWED_SENSOR_COUNT_DIFF $($T.hardware)/$($T.count)"
 $raw=@{'0000000b'=1;'00000015'=2;'00000029'=4;'00000033'=5;'0000003d'=6;'00000052'=8;'0000008d'=14;'000000a1'=16;'0000015f'=35}
 foreach($h in $raw.Keys){Need ($T.rows.ContainsKey($h) -and $T.rows[$h].type_num -eq $raw[$h]) "PHYSICAL_SENSOR_HANDLE_DIFF $h"}
 Need ($T.sha256 -ceq $referenceSHA) "REVIEWED_R7_TABLE_DIFF $($T.sha256)"
}
function Table {return (Parse-Table (Get-Shell 'dumpsys -t 4 sensorservice' 'static sensor table' 262144 8000))}
function New-Live([string]$Kind,[string[]]$Argv,[string]$Slpi){
 return [FlameR10SensorHost.Live]::new($Adb,(Adb-Args $Argv),$Kind,$Slpi)
}
function Check-Live {
 foreach($m in $monitors){
  $v=$m.Snapshot()
  Need ($v.Alive -and !$v.Error -and $v.ErrBytes -eq 0 -and ($v.Kind -cne 'kernel' -or $v.Lines -gt 0)) "LIVE_SENSOR_COLLECTOR_UNPROVEN $($v.Kind)"
  Need ($v.Counts.Count -eq 0) ("SENSOR_OR_KERNEL_BREAKER "+$v.Kind+":"+($v.Counts.Keys -join ','))
 }
}
function Diagnostic-Snapshot {
 # Optional nonpersist R11 recovery diagnostics; absence is not readiness
 # failure, nor may a phase string substitute for the actual sensor table.
 $cmd=@()
 foreach($k in @('recovery_diag','watch_started','watch_running_observed','proactive_attempted','proactive_listener_started','proactive_phase','boot_epoch','listener_epoch','listener_attempt_epoch','recovery_epoch','recovery_phase','recovery_attempted','recovery_hal_started','rpc_failed','rpc_stage','suid_observed')){
  $cmd+=("printf $k=; getprop vendor.flame.sensor.$k")
 }
 $cmd+=('printf watch_service=; getprop init.svc.vendor.flame-ssc-watch',
        'printf slpi_crash_count=; p=/sys/devices/platform/soc/5c00000.remoteproc/flame_slpi_crash_count; if [ -r $p ]; then cat $p 2>/dev/null || echo UNAVAILABLE; else echo UNAVAILABLE; fi')
 try{
  $text=Get-Shell ($cmd -join '; ') 'optional R11 SSC diagnostics' 8192 3500
  $data=[ordered]@{}
  foreach($line in ($text -split '\r?\n')){
   if(!$line.Trim()){continue};$at=$line.IndexOf('=');if($at -lt 1){continue}
   $name=$line.Substring(0,$at);$value=$line.Substring($at+1).Trim()
   if($name -cmatch '^[a-z_]{1,40}$' -and !$data.Contains($name)){$data[$name]=$value}
  }
  return [ordered]@{available=$true;values=$data}
 }catch{return [ordered]@{available=$false;reason='optional_snapshot_unavailable'}}
}
function Poll-Sensors([bool]$Full){
 Check-Live;$now=Identity;Same-Identity $base $now;$hash=$null;$diagnostics=$null
 if($Full){
  $t=Table
  if($t.sha256 -cne $baselineTable.sha256){
   $removed=@($baselineTable.canonical.Keys|Where-Object{!$t.canonical.Contains($_)})
   $added=@($t.canonical.Keys|Where-Object{!$baselineTable.canonical.Contains($_)})
   $changed=@($t.canonical.Keys|Where-Object{$baselineTable.canonical.Contains($_) -and $baselineTable.canonical[$_] -cne $t.canonical[$_]})
   $script:delta=[ordered]@{added=$added;removed=$removed;changed=$changed;old_hardware=$baselineTable.hardware;new_hardware=$t.hardware}
   throw "SAME_BOOT_SENSOR_TABLE_CHANGED $($t.sha256)"
  }
  Require-R7 $t;$now=Identity;Same-Identity $base $now;$hash=$t.sha256
  $diagnostics=Diagnostic-Snapshot
 }
 Check-Live;$samples.Add([ordered]@{uptime=$now.uptime;identity_same=$true;table_sha256=$hash;diagnostics=$diagnostics})
 return $now
}
function Write-Atomic([string]$Name,$Object){
 # Windows PowerShell 5.1 / .NET Framework may bind $null as empty
 # string for File.Replace's backup argument. Never use a null/empty path.
 # All three files are in the same new local observation directory.
 $dir=[IO.Path]::GetFullPath($OutputDir)
 $dest=Join-Path $dir $Name
 $nonce=[guid]::NewGuid().ToString('N')
 $tmp=Join-Path $dir ("atomic-"+$nonce+".tmp")
 $backupPaths=@()
 $fs=[IO.File]::Open($tmp,[IO.FileMode]::CreateNew,[IO.FileAccess]::Write,[IO.FileShare]::None)
 try{
  $w=[IO.StreamWriter]::new($fs,[Text.UTF8Encoding]::new($false),4096,$true)
  try{$w.Write(($Object|ConvertTo-Json -Depth 12 -Compress));$w.Flush()}finally{$w.Dispose()}
 }finally{$fs.Dispose()}
 $published=$false
 for($i=0;$i -lt 8;$i++){
  try{
   if([IO.File]::Exists($dest)){
    # Unique, nonempty real backup on same volume; File.Replace publishes
    # atomically even if a compatible reader still holds the old file.
    $backup=Join-Path $dir ("atomic-"+$nonce+"-"+$i+".bak")
    $backupPaths+=@($backup)
    [IO.File]::Replace($tmp,$dest,$backup)
   }else{[IO.File]::Move($tmp,$dest)}
   $published=$true;break
  }catch{
   # If source disappeared during a failing replace, publication is unknown.
   # Never infer success from existence of the destination; retain evidence.
   if($i -eq 7 -or ![IO.File]::Exists($tmp)){throw}
   Start-Sleep -Milliseconds 35
  }
 }
 Need $published 'LOCAL_ATOMIC_PUBLICATION_UNPROVEN'
 # Only delete backups that this invocation generated, after successful
 # publication. The failed-write temp/backup are left for read-only recovery.
 foreach($backup in $backupPaths){
  for($j=0;$j -lt 8;$j++){
   # Delete(nonexistent) is a no-op; an access-denied path must throw,
   # not be silently skipped because File.Exists returns false.
   try{[IO.File]::Delete($backup);break}catch{if($j -eq 7){throw};Start-Sleep -Milliseconds 50}
  }
  Need (![IO.File]::Exists($backup)) 'LOCAL_ATOMIC_BACKUP_CLEANUP_UNPROVEN'
 }
}
function Guard-Record([string]$State,[string]$Reason=''){
 return [ordered]@{state=$State;reason=$Reason;host_epoch_ms=[DateTimeOffset]::UtcNow.ToUnixTimeMilliseconds();boot=if($base){$base.boot}else{$null};release=$KernelRelease;uid=if($base){$base.uid}else{$null};slot=if($base){$base.slot}else{$null};system_server=if($base){$base.procs.system_server}else{$null};hal=if($base){$base.procs.hal}else{$null};table_sha256=if($baselineTable){$baselineTable.sha256}else{$null};accepted_stages=@($accepted);planned_stages=@($script:stages);plan_mode=$script:plan.Mode;plan_bound=$script:plan.Bound;encoder_mask_bound=$script:plan.MaskBound;encoder_raw=$script:plan.Raw;encoder_admitted=$script:plan.Admitted;window_complete=$script:windowComplete;active_observed_ms=$script:activeObservedMs;sleep_pause_nonce=$script:sleepPauseNonce}
}
function Guard-Status([string]$State,[string]$Reason=''){Write-Atomic 'guard-status.json' (Guard-Record $State $Reason)}
function Guard-Requests([ValidateSet('OBSERVING','READY')][string]$State){
 # OBSERVING authorizes only a freshly checked current identity/table, not a
 # completed stability window. Only the real elapsed/sample gate can set READY.
 Need ($script:windowComplete -eq ($State -ceq 'READY')) 'GUARD_WINDOW_STATE_MISMATCH'
 Need (!(Test-Path -LiteralPath (Join-Path $OutputDir 'guard-cancel.json'))) 'PARENT_CANCELLED'
 if($State -ceq 'OBSERVING'){
  Need (!(Test-Path -LiteralPath (Join-Path $OutputDir 'guard-complete.json'))) 'PREMATURE_GUARD_COMPLETE'
 }
 $all=@(Get-ChildItem -LiteralPath $OutputDir -Filter 'guard-request-*.json' -File)
 Need ($all.Count -le $stages.Count) 'EXTRA_GUARD_REQUESTS';$pending=@()
 foreach($f in $all){Need ($f.Name -cmatch '^guard-request-([a-f0-9]{32})\.json$') 'BAD_GUARD_NONCE';$n=$Matches[1];if(!$doneNonces.ContainsKey($n)){$pending+=@([pscustomobject]@{nonce=$n;path=$f.FullName;len=$f.Length})}}
 Need (@(Get-ChildItem -LiteralPath $OutputDir -Filter 'guard-sleep-*.json' -File).Count -eq 0) 'SLEEP_MARKER_INVALID_IN_AWAKE_MODE'
 Need ($pending.Count -le 1) 'CONCURRENT_GUARD_REQUESTS'
 if($pending.Count -eq 0){return $false}
 Need ($State -ceq 'READY' -and $script:windowComplete) 'R16 STABILITY WINDOW REQUIRED BEFORE PHYSICAL STAGE'
 Need ($script:pausedTotalMs -eq 0 -and !$script:sleepPauseNonce) 'AWAKE_GUARD_UNEXPECTED_PAUSE'
 $r=$pending[0];Need ($accepted.Count -lt $stages.Count -and $r.len -ge 2 -and $r.len -le 512) 'BAD_GUARD_REQUEST'
 $j=Get-Content -LiteralPath $r.path -Raw|ConvertFrom-Json
 Need ((@($j.PSObject.Properties.Name|Sort-Object) -join ',') -ceq 'nonce,stage' -and $j.nonce -ceq $r.nonce -and $j.stage -ceq $stages[$accepted.Count]) 'GUARD_STAGE_OR_NONCE_MISMATCH'
 [void](Poll-Sensors $true)
 if($j.stage -ceq 'after-core' -and $PlanMode.Contains('E')){
  Need (!$script:plan.Bound -and !$script:plan.MaskBound) 'R16 encoder plan may bind only once'
  $mask=Get-R16EncoderMask (Get-Shell 'cat /sys/bus/platform/devices/aa00000.video-codec/flame_encoder_fw' 'R16 actual firmware admission' 4096 5000)
  $new=New-R16SensorPlan $PlanMode -MaskBound -Raw $mask.Raw -Admitted $mask.Admitted
  Need (Test-R16PlanPrefix @($script:stages) @($new.Stages)) 'R16 encoder plan changed fixed prefix'
  $script:plan=$new;$script:stages=@($new.Stages)
 }
 $script:accepted+=@($j.stage);Need (Test-R16PlanPrefix @($script:accepted) @($script:stages)) 'R16 stage prefix mismatch';$doneNonces[$r.nonce]=$true
 $g=Guard-Record $State;$g['nonce']=$j.nonce;$g['stage']=$j.stage
 Write-Atomic ("guard-response-"+$r.nonce+".json") $g;Guard-Status $State
 return $true
}
function Guard-Ready {
 Need $script:windowComplete 'GUARD_WINDOW_NOT_COMPLETE'
 Guard-Status 'READY';$phaseMs=if($PlanMode.Contains('E')){1200000}elseif($PlanMode.Contains('D')){600000}else{180000};$until=$clock.ElapsedMilliseconds+$phaseMs;$next=$clock.ElapsedMilliseconds+5000;$full=$clock.ElapsedMilliseconds+20000
 while($clock.ElapsedMilliseconds -lt $until){
  Need (!(Test-Path -LiteralPath (Join-Path $OutputDir 'guard-cancel.json'))) 'PARENT_CANCELLED'
  if(Test-Path -LiteralPath (Join-Path $OutputDir 'guard-complete.json')){
   Need ($script:windowComplete -and $script:plan.Bound -and ($accepted -join ',') -ceq ($script:stages -join ',')) 'PREMATURE_GUARD_COMPLETE'
   [void](Poll-Sensors $true);Guard-Status 'FINALIZING';return
  }
  if(Guard-Requests 'READY'){
   $next=$clock.ElapsedMilliseconds+5000;$full=$clock.ElapsedMilliseconds+20000
  }elseif($clock.ElapsedMilliseconds -ge $next){
   $f=$clock.ElapsedMilliseconds -ge $full;[void](Poll-Sensors $f);Guard-Status 'READY';$next=$clock.ElapsedMilliseconds+5000;if($f){$full=$clock.ElapsedMilliseconds+20000}
  }else{Check-Live;Start-Sleep -Milliseconds 250}
 }
 throw 'GUARD_PARENT_DEADLINE'
}
if($SelfTest){
 # Host-only checks; no adb or phone. Full runtime self-test for Windows reviewers.
 $a=[FlameR10SensorHost.Live]::Classify('W ASH : Watchdog timed out during batch; forcing SLPI SSR','halpid','')
 Need ($a -ceq 'ash_watchdog_ssr') 'LOG_CLASSIFIER_SELFTEST'
 Need ($null -eq [FlameR10SensorHost.Live]::Classify('E AndroidRuntime: org.protonaosp.elmyra','crash','')) 'UNRELATED_CRASH_SELFTEST'
 $child=Join-Path $PSHOME 'powershell.exe'
 $r=[FlameR10SensorHost.ReadOnly]::Run($child,'-NoProfile -Command "Write-Output device; exit 7"',512,10000)
 Need ($r.Code -eq 7 -and $r.Drain -and $r.Output.Trim() -ceq 'device') 'NUMERIC_EXIT_SELFTEST'
 $r2=[FlameR10SensorHost.ReadOnly]::Run($child,'-NoProfile -Command "1..1000 | ForEach-Object { [Console]::Out.WriteLine(''x''); [Console]::Error.WriteLine(''y'') }; exit 0"',512,10000)
 Need ($r2.Code -eq 125 -and $r2.ActualExitCode -eq 0 -and $r2.Drain -and $r2.Truncated -and $r2.ErrBytes -gt 0) 'BOUNDED_DUAL_PIPE_SELFTEST'
 $rr1='0x0000000b) Synthetic X | mock | ver: 1 | type: android.sensor.accelerometer(1) | perm: n/a | flags: 0x00000000'
 $rr2='0x00000015) Synthetic Y | mock | ver: 1 | type: android.sensor.magnetic_field(2) | perm: n/a | flags: 0x00000000'
 $detail=' continuous | minRate=1.00Hz | maxRate=100.00Hz | no batching | non-wakeUp |'
 $m1=Parse-Table (@('Total 2 h/w sensors,','Sensor List:',$rr1,$detail,$rr2,$detail,'Fusion States:','Recent Sensor events:','private=ignored') -join [char]10)
 $m2=Parse-Table (@('Total 2 h/w sensors,','Sensor List:',$rr2,$detail,$rr1,$detail,'Fusion States:','other=ignored') -join [char]10)
 Need ($m1.sha256 -ceq $m2.sha256 -and $m1.count -eq 2) 'ORDER_INDEPENDENT_TABLE_SELFTEST'

 # The original runtime failure occurred only on the second status update.
 # Exercise the exact production writer repeatedly with actual Windows paths,
 # including a reader that permits atomic replacement of its old handle.
 $OutputDir=Join-Path ([IO.Path]::GetTempPath()) ("flame-r10-atomic-test-"+[guid]::NewGuid().ToString('N'))
 [void](New-Item -ItemType Directory -Path $OutputDir)
 try{
  for($i=0;$i -lt 12;$i++){
   Write-Atomic 'guard-status.json' ([ordered]@{state='OBSERVING';seq=$i})
   $got=Get-Content -LiteralPath (Join-Path $OutputDir 'guard-status.json') -Raw|ConvertFrom-Json
   Need ($got.state -ceq 'OBSERVING' -and $got.seq -eq $i) 'ATOMIC_REPEATED_REPLACE_SELFTEST'
  }
  $path=Join-Path $OutputDir 'guard-status.json'
  $old=[IO.File]::Open($path,[IO.FileMode]::Open,[IO.FileAccess]::Read,([IO.FileShare]::ReadWrite -bor [IO.FileShare]::Delete))
  try{
   Write-Atomic 'guard-status.json' ([ordered]@{state='READY';seq=12})
   $got=Get-Content -LiteralPath $path -Raw|ConvertFrom-Json
   Need ($got.state -ceq 'READY' -and $got.seq -eq 12) 'ATOMIC_SHARED_READER_SELFTEST'
   $reader=[IO.StreamReader]::new($old,[Text.Encoding]::UTF8,$true,4096,$true)
   try{$before=$reader.ReadToEnd()|ConvertFrom-Json}finally{$reader.Dispose()}
   Need ($before.state -ceq 'OBSERVING' -and $before.seq -eq 11) 'ATOMIC_OLD_HANDLE_SELFTEST'
  }finally{$old.Dispose()}
  Write-Atomic 'guard-status.json' ([ordered]@{state='STOP';seq=13})
  Write-Atomic 'sensor-stability.json' ([ordered]@{status='STOP';reason='selftest'})
  Need (@(Get-ChildItem -LiteralPath $OutputDir -File).Count -eq 2) 'ATOMIC_TEMP_OR_BACKUP_REMAINS_SELFTEST'
  Need ((Get-Content -LiteralPath $path -Raw|ConvertFrom-Json).state -ceq 'STOP') 'ATOMIC_FINAL_STATUS_SELFTEST'
  Write-Host 'PASS_ATOMIC_REPLACE_SELFTEST (14 status writes, active compatible old reader, final report, no leftovers)'
 }finally{
  # Unique directory created above; clean only the files created by this test.
  Remove-Item -LiteralPath $OutputDir -Recurse -Force
 }
 Write-Host 'PASS_HOST_SELFTEST (no device)';exit 0
}
Need $ReviewedReadOnly.IsPresent 'Explicit read-only reviewed run required'
$Adb=(Resolve-Path -LiteralPath $Adb).ProviderPath
Need (!(Test-Path -LiteralPath $OutputDir)) 'Output directory must be new'
[void](New-Item -ItemType Directory -Path $OutputDir)
Remove-Item Env:ANDROID_SERIAL -ErrorAction SilentlyContinue
$result=[ordered]@{status='STOP';reason='not_started';scope='read-only observation'}
try{
 Need ((Read-Adb @('get-state') 'get-state' 512 8000).Trim() -ceq 'device') 'ADB_OFFLINE'
 $base=Identity;$slpi=$base.remoteprocs.slpi.id;$hp=$base.procs.hal.pid
 $monitors+=New-Live 'tags' @('logcat','-b','main','-b','system','-T','1','-v','threadtime','ASH:V','libash:V','sensors:V','sensors.ssc.so:V','SensorService:V','SensorDevice:V','HalProxy:V','FlameSscReady:V','FlameSensorListener:V','QCCI:V','SensorHAL:V','*:S') $slpi
 $monitors+=New-Live 'halpid' @('logcat','-b','main','-b','system','-T','1','-v','threadtime',("--pid="+$hp)) $slpi
 $monitors+=New-Live 'crash' @('logcat','-b','crash','-T','1','-v','threadtime','DEBUG:V','libc:F','*:S') $slpi
 $monitors+=New-Live 'kernel' @('shell','dmesg','-w') $slpi
 Start-Sleep -Milliseconds 1200;Check-Live
 Same-Identity $base (Identity);$baselineTable=Table;Require-R7 $baselineTable
 [void](Poll-Sensors $true)
 $begin=$clock.ElapsedMilliseconds;$end=$begin+1000*$ObserveSeconds;$nextFull=$begin+20000;$nextPoll=$begin+5000;$polls=0
 if($Guard){Guard-Status 'OBSERVING'}
 while($clock.ElapsedMilliseconds -lt $end){
  # R16 first establishes the complete real passive stability window.
  # Any physical-stage nonce while OBSERVING is rejected, not granted early.
  if($Guard -and (Guard-Requests 'OBSERVING')){
   $polls++;$nextPoll=$clock.ElapsedMilliseconds+5000;$nextFull=$clock.ElapsedMilliseconds+20000
   continue
  }
  if($clock.ElapsedMilliseconds -ge $nextPoll){
   $f=$clock.ElapsedMilliseconds -ge $nextFull;$now=Poll-Sensors $f;$polls++
   if($f){$nextFull=$clock.ElapsedMilliseconds+20000}
   if($Guard){Guard-Status 'OBSERVING'}
   $nextPoll=$clock.ElapsedMilliseconds+5000
  }else{
   Check-Live;$remaining=[Math]::Min($end-$clock.ElapsedMilliseconds,$nextPoll-$clock.ElapsedMilliseconds)
   if($remaining -gt 0){Start-Sleep -Milliseconds ([int][Math]::Min(250,$remaining))}
  }
 }
 $now=Poll-Sensors $true
 $script:activeObservedMs=$clock.ElapsedMilliseconds-$begin-$script:pausedTotalMs
 Need ($now.uptime -ge 300 -and $script:activeObservedMs -ge 1000*$ObserveSeconds -and $polls -ge 40 -and @($samples|Where-Object{$null -ne $_.table_sha256}).Count -ge 12) 'OBSERVATION_WINDOW_INCOMPLETE'
 $script:windowComplete=$true
 if($Guard){Guard-Ready}
 Check-Live;$result.status='PASS_OBSERVED_SENSOR_STABILITY';$result.reason='window_complete'
}catch{$result.status='STOP';$result.reason=$_.Exception.Message}
finally{
 $ls=@()
 foreach($m in $monitors){
  try{
   $v=$m.Stop();$ls+=@($v)
   if(!$v.WasAliveAtStop -or !$v.Closed -or $v.Error -or $v.ErrBytes -ne 0 -or $v.Counts.Count -gt 0){if($result.status -ne 'STOP'){$result.status='STOP';$result.reason='FINAL_LIVE_DRAIN_UNPROVEN'}}
  }catch{$result.status='STOP';$result.reason='FINAL_LIVE_DRAIN_EXCEPTION'}
 }
 $result['monitors']=$ls;$result['initial_identity']=$base;$result['initial_table_sha256']=if($baselineTable){$baselineTable.sha256}else{$null}
 $result['expected_r7_sha256']=$referenceSHA;$result['table_delta']=$delta;$result['samples']=$samples.ToArray();$result['elapsed_ms']=$clock.ElapsedMilliseconds;$result['window_complete']=$script:windowComplete;$result['accepted_stages']=@($accepted);$result['planned_stages']=@($script:stages);$result['plan_mode']=$script:plan.Mode;$result['plan_bound']=$script:plan.Bound;$result['encoder_mask_bound']=$script:plan.MaskBound;$result['encoder_raw']=$script:plan.Raw;$result['encoder_admitted']=$script:plan.Admitted;$result['passive_sleep_pause_ms']=$script:pausedTotalMs;$result['active_observed_ms']=$script:activeObservedMs
 if($Guard){
  try{Guard-Status $(if($result.status -eq 'STOP'){'STOP'}else{'DONE'}) $result.reason}
  catch{
   $result.status='STOP'
   $result['status_publication_error']=$_.Exception.Message
   $result.reason='LOCAL_GUARD_STATUS_PUBLICATION_UNPROVEN'
  }
 }
 # A failed status refresh must not suppress the separate final report
 # or convert a stale READY heartbeat into a usable pass.
 try{Write-Atomic 'sensor-stability.json' $result}
 catch{Write-Warning ("Cannot publish local final report: "+$_.Exception.Message);$result.status='STOP';$result.reason='LOCAL_FINAL_REPORT_PUBLICATION_UNPROVEN'}
 Write-Host "$($result.status): $($result.reason)"
}
if($result.status -eq 'STOP'){exit 4}
exit 0
