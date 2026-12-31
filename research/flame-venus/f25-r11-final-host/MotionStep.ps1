#requires -Version 5.1
# Invoked as a separate host child by the one integrated R10 wrapper.
# Actual ordinary/uncalibrated/fused public NDK samples; separate passive display
# auto-brightness observation. Never root/unroot, modify settings, trigger SSR,
# reset hardware, or load modules. Only own verified temporary executable.
[CmdletBinding(DefaultParameterSetName='Run')]
param(
 [Parameter(Mandatory=$true,ParameterSetName='Run')][string]$Adb,
 [Parameter(Mandatory=$true,ParameterSetName='Run')][ValidatePattern('^[A-Za-z0-9_.:-]{1,100}$')][string]$Serial,
 [Parameter(Mandatory=$true,ParameterSetName='Run')][string]$MotionBinary,
 [Parameter(Mandatory=$true,ParameterSetName='Run')][ValidatePattern('^[a-f0-9]{64}$')][string]$ExpectedSHA,
 [Parameter(Mandatory=$true,ParameterSetName='Run')][string]$OutputDir,
 [Parameter(ParameterSetName='Run')][switch]$Reviewed,
 [Parameter(ParameterSetName='Run')][switch]$ObserveDisplayAls,
 [Parameter(ParameterSetName='SelfTest')][switch]$SelfTest
)
$ErrorActionPreference='Stop';Set-StrictMode -Version Latest
if(-not ('FlameR10MotionHost.ReadOnly' -as [type])){
 Add-Type -TypeDefinition @'
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading;
using System.Threading.Tasks;

namespace FlameR10MotionHost {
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
            if(millis<=0||millis>60000)throw new ArgumentException("bounded timeout");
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
function Need([bool]$Ok,[string]$Reason){if(!$Ok){throw $Reason}}
function Q([string]$V){if($V -match '[\x00-\x1f"]'){throw 'Unsafe native argument'};return '"'+($V -replace '(\\+)$','$1$1')+'"'}
function Call([string[]]$Args2,[int]$Cap=65536,[int]$Ms=8000){
 $a=(@('-s',$Serial)+$Args2|ForEach-Object{Q $_}) -join ' '
 return [FlameR10MotionHost.ReadOnly]::Run($Adb,$a,[Math]::Max(512,$Cap),$Ms)
}
function Must([string[]]$Args2,[string]$Label,[int]$Cap=65536,[int]$Ms=8000){
 $r=Call $Args2 $Cap $Ms
 Need ($r.Code -eq 0 -and $r.Drain -and !$r.Truncated) "$Label rc=$($r.Code) drain=$($r.Drain)"
 return $r.Output.Trim()
}
function Shell([string]$Cmd,[string]$Label,[int]$Cap=65536,[int]$Ms=8000){return (Must @('shell',$Cmd) $Label $Cap $Ms)}
function Identity{
 $b=Shell 'cat /proc/sys/kernel/random/boot_id' 'boot' 512
 $p=Shell 'pidof system_server' 'pid' 512
 Need ($b -cmatch '^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$' -and $p -cmatch '^[1-9][0-9]{0,9}$') 'Unproven boot/system_server'
 Need ((Shell 'getprop ro.product.vendor.device' 'board' 512) -ceq 'flame' -and (Shell 'getenforce' 'policy' 512) -ceq 'Enforcing' -and (Shell 'getprop sys.boot_completed' 'boot-complete' 512) -ceq '1') 'Not stable authorized Flame'
 $u=Shell 'id -u' 'uid' 512;Need (@('0','2000') -ccontains $u) 'Unexpected shell UID'
 return [ordered]@{boot=$b;system_server=$p;uid=$u}
}
function Same($a,$b){Need ($a.boot -ceq $b.boot -and $a.system_server -ceq $b.system_server -and $a.uid -ceq $b.uid) 'Boot, PID or UID changed'}
function Parse-Display([string]$Text){
 # Read only exact AOSP17 AutomaticBrightnessController/DisplayPowerState
 # field names. Never store whole dumpsys or app/client lines. If multiple
 # controllers disagree about a field, return unknown rather than guess.
 $all=@{};$fields=@('mAmbientLux','mAmbientLuxValid','mScreenAutoBrightness','mLightSensorEnabled','mScreenBrightness','mUseAutoBrightness','mLightSensor')
 foreach($k in $fields){$all[$k]=@()}
 foreach($line in ($Text -split '\r?\n')){
  $m=[regex]::Match($line,'^\s*(mAmbientLux|mAmbientLuxValid|mScreenAutoBrightness|mLightSensorEnabled|mScreenBrightness|mUseAutoBrightness|mLightSensor)\s*=\s*(.*?)\s*$')
  if(!$m.Success){continue}
  $k=$m.Groups[1].Value;$v=$m.Groups[2].Value.Trim()
  if($k -ceq 'mLightSensor'){
   # Store only known sensor descriptor fields, not arbitrary text.
   $nm=[regex]::Match($v,'name[= ]+["'']?([^,"''}]{1,100})')
   $typ=[regex]::Match($v,'(?:stringType|type)[= ]+([^, }]{1,100})')
   $hdl=[regex]::Match($v,'handle[= ]+(0x[0-9a-fA-F]+|[0-9]+)')
   if($v -ceq 'null'){$v='null'}
   elseif($nm.Success){$v=$nm.Groups[1].Value.Trim();if($typ.Success){$v+=' type='+$typ.Groups[1].Value};if($hdl.Success){$v+=' handle='+$hdl.Groups[1].Value}}
   else{$v='present_unspecified'}
  }elseif($k -in @('mAmbientLuxValid','mLightSensorEnabled','mUseAutoBrightness')){
   if($v -cnotmatch '^(true|false)$'){continue}
  }else{
   if($v -cnotmatch '^-?[0-9]+(?:\.[0-9]+)?(?:[Ee][+-]?[0-9]+)?$'){continue}
   try{$n=[double]::Parse($v,[Globalization.CultureInfo]::InvariantCulture);if([double]::IsNaN($n)-or[double]::IsInfinity($n)-or$n -lt 0){continue};$v=$n.ToString('R',[Globalization.CultureInfo]::InvariantCulture)}catch{continue}
  }
  $all[$k]+= @($v)
 }
 $o=[ordered]@{}
 foreach($k in $fields){
  $vals=@($all[$k]|Sort-Object -Unique)
  $o[$k]=if($vals.Count -eq 1){$vals[0]}else{$null}
  if($vals.Count -gt 1){$o[$k+'_ambiguous']=$true}
 }
 return $o
}
function Display-Snapshot{
 # Actual setting read only. Do not touch slider/system settings.
 $mode=Shell 'settings get system screen_brightness_mode' 'brightness-mode' 512
 # RAM-only capture; never store raw dumpsys text.
 $d=Call @('shell','dumpsys','-t','5','display') 524288 10000
 if($d.Code -ne 0 -or !$d.Drain -or $d.Truncated){return [ordered]@{mode=$mode;fields=$null;read_error=$true}}
 return [ordered]@{mode=$mode;fields=(Parse-Display $d.Output);read_error=$false}
}
function Compare-Display($Dark,$Light){
 if($Dark.mode -eq '0' -and $Light.mode -eq '0'){return 'MODE_OFF'}
 if($Dark.mode -ne '1' -or $Light.mode -ne '1' -or !$Dark.fields -or !$Light.fields){return 'UNPROVEN'}
 $a=$Dark.fields;$b=$Light.fields
 if($a.mAmbientLuxValid -cne 'true' -or $b.mAmbientLuxValid -cne 'true' -or
    $null -eq $a.mAmbientLux -or $null -eq $b.mAmbientLux){return 'AUTO_LUX_UNPROVEN'}
 $iv=[Globalization.CultureInfo]::InvariantCulture
 $d=[double]::Parse($a.mAmbientLux,$iv);$l=[double]::Parse($b.mAmbientLux,$iv)
 if($l-$d -lt [Math]::Max(0.5,0.15*$d)){return 'AUTO_LUX_NOT_OBSERVED_CHANGING'}
 if($null -eq $a.mScreenAutoBrightness -or $null -eq $b.mScreenAutoBrightness){return 'AMBIENT_RESPONDS_AUTO_BRIGHTNESS_UNPROVEN'}
 $x=[double]::Parse($a.mScreenAutoBrightness,$iv);$y=[double]::Parse($b.mScreenAutoBrightness,$iv)
 $scale=if([Math]::Max($x,$y) -le 1.0){0.01}else{1.0}
 if($y-$x -lt $scale){return 'AMBIENT_RESPONDS_AUTO_BRIGHTNESS_UNCHANGED'}
 if($null -eq $a.mScreenBrightness -or $null -eq $b.mScreenBrightness){return 'AMBIENT_AND_CONTROLLER_RESPOND_ACTUAL_BRIGHTNESS_UNPROVEN'}
 $xx=[double]::Parse($a.mScreenBrightness,$iv);$yy=[double]::Parse($b.mScreenBrightness,$iv)
 $actualScale=if([Math]::Max($xx,$yy) -le 1.0){0.01}else{1.0}
 if($yy-$xx -lt $actualScale){return 'AMBIENT_AND_CONTROLLER_RESPOND_SCREEN_UNCHANGED'}
 return 'AUTO_BRIGHTNESS_RESPONSE_OBSERVED'
}
function Parse-Samples([string]$Text){
 $rows=@();$keys=@{};$windows=@()
 foreach($line in ($Text -split '\r?\n')){
  if($line -match '^window_status window=([12]) complete=1 elapsed_ms=(\d+)'){if([int]$Matches[2] -ge 10000){$windows+=@($Matches[1])};continue}
  $m=[regex]::Match($line,'^sample window=([12]) family=(physical|uncal|fusion) type=(\d+) handle=(0x[0-9a-f]+) status=([a-z_]+) events=(\d+) changes=(\d+) stale=(\d+) invalid=(\d+) out_of_order=(\d+) wrong_handle=(\d+) span_ms=(\d+) max_gap_ms=(\d+) disable_rc=(-?\d+)')
  if(!$m.Success){continue}
  $w=[int]$m.Groups[1].Value;$family=$m.Groups[2].Value;$type=[int]$m.Groups[3].Value;$h=$m.Groups[4].Value;$key="$w/$type"
  Need (!$keys.ContainsKey($key)) 'Duplicate actual sample row';$keys[$key]=$true
  $rows+=@([ordered]@{window=$w;family=$family;type=$type;handle=$h;status=$m.Groups[5].Value;events=[int]$m.Groups[6].Value;changes=[int]$m.Groups[7].Value;stale=[int]$m.Groups[8].Value;invalid=[int]$m.Groups[9].Value;out_of_order=[int]$m.Groups[10].Value;wrong_handle=[int]$m.Groups[11].Value;span_ms=[int]$m.Groups[12].Value;max_gap_ms=[int]$m.Groups[13].Value;disable_rc=[int]$m.Groups[14].Value;aggregate_line=$line})
 }
 $known=@{1='0xb';4='0x29';2='0x15';5='0x33';8='0x52';6='0x3d';14='0x8d';16='0xa1';35='0x15f';9='0x8007';10='0x8008';11='0x800a';15='0x8005';20='0x8006'}
 $verified=@{physical=0;uncal=0;fusion=0};$bad=$false
 foreach($r in $rows){
  if(!$known.ContainsKey($r.type)){throw 'Unexpected sample type'}
  if($r.status -ceq 'verified'){
   Need ($r.handle -ceq $known[$r.type] -and $r.events -gt 0 -and $r.invalid -eq 0 -and $r.out_of_order -eq 0 -and $r.wrong_handle -eq 0 -and $r.disable_rc -eq 0) 'Inconsistent verified sensor proof'
   $family=if(@(1,4,2,5,8,6) -contains $r.type){'physical'}elseif(@(14,16,35) -contains $r.type){'uncal'}else{'fusion'}
   Need ($family -ceq $r.family) 'Sensor family mismatch';$verified[$family]++
  }
  if($r.status -in @('io_failure','invalid','registration_failure') -or $r.disable_rc -ne 0 -or $r.invalid -ne 0 -or $r.out_of_order -ne 0 -or $r.wrong_handle -ne 0){$bad=$true}
 }
 $complete=$rows.Count -eq 28 -and @($windows|Sort-Object -Unique).Count -eq 2
 return [ordered]@{rows=$rows;complete=$complete;physical6_both=($complete -and $verified.physical -eq 12);uncal3_both=($complete -and $verified.uncal -eq 6);fusion5_both=($complete -and $verified.fusion -eq 10);transport_or_data_fault=$bad}
}
if($SelfTest){
 $dark=[ordered]@{mode='1';fields=(Parse-Display "  mAmbientLux=2.0`nmAmbientLuxValid=true`nmScreenAutoBrightness=0.1`nmScreenBrightness=0.1")}
 $light=[ordered]@{mode='1';fields=(Parse-Display "  mAmbientLux=50.0`nmAmbientLuxValid=true`nmScreenAutoBrightness=0.5`nmScreenBrightness=0.5")}
 Need ((Compare-Display $dark $light) -ceq 'AUTO_BRIGHTNESS_RESPONSE_OBSERVED') 'DISPLAY_SELFTEST'
 $dark.mode='0';$light.mode='0';Need ((Compare-Display $dark $light) -ceq 'MODE_OFF') 'MODE_SELFTEST'
 $ls=@()
 foreach($w in @(1,2)){
  $ls+=("window_status window=$w complete=1 elapsed_ms=10000")
  foreach($x in @(@(1,'0xb','physical'),@(4,'0x29','physical'),@(2,'0x15','physical'),@(5,'0x33','physical'),@(8,'0x52','physical'),@(6,'0x3d','physical'),@(14,'0x8d','uncal'),@(16,'0xa1','uncal'),@(35,'0x15f','uncal'),@(9,'0x8007','fusion'),@(10,'0x8008','fusion'),@(11,'0x800a','fusion'),@(15,'0x8005','fusion'),@(20,'0x8006','fusion'))){
   $ls+=("sample window=$w family="+$x[2]+" type="+$x[0]+" handle="+$x[1]+" status=verified events=20 changes=5 stale=0 invalid=0 out_of_order=0 wrong_handle=0 span_ms=2000 max_gap_ms=100 disable_rc=0")
  }
 }
 $t=Parse-Samples ($ls -join [char]10)
 Need ($t.physical6_both -and $t.uncal3_both -and $t.fusion5_both -and !$t.transport_or_data_fault) 'MOTION_SUMMARY_SELFTEST'

 Write-Host 'PASS display parser self-test (synthetic only, no device)';exit 0
}
Need $Reviewed.IsPresent 'Explicit reviewed motion step required'
$Adb=(Resolve-Path -LiteralPath $Adb).ProviderPath
$MotionBinary=(Resolve-Path -LiteralPath $MotionBinary).ProviderPath
Need ($ExpectedSHA -ceq '1579f9f61daf2fee8bb2c4e831811e40068b62a42176059c55bfcf5393b29a95') 'Reviewed motion SHA mismatch'
Need (!(Test-Path -LiteralPath $OutputDir)) 'Output dir must be new'
[void](New-Item -ItemType Directory -Path $OutputDir)
$guard=[IO.File]::Open($MotionBinary,[IO.FileMode]::Open,[IO.FileAccess]::Read,[IO.FileShare]::Read)
$sha=[Security.Cryptography.SHA256]::Create();$remote='';$base=$null;$remoteExited=$false;$launched=$false;$transportOK=$false
$result=[ordered]@{status='STOP';physical='UNPROVEN';uncal='UNPROVEN';fusion='UNPROVEN';auto_brightness='DEFERRED_USER';reason='not_started'}
try{
 $digest=[BitConverter]::ToString($sha.ComputeHash($guard)).Replace('-','').ToLowerInvariant();$guard.Position=0
 Need ($digest -ceq $ExpectedSHA -and $guard.Length -eq 14392) 'Local probe bytes mismatch'
 $base=Identity
 $remote='/data/local/tmp/flame-r10-motion-'+[guid]::NewGuid().ToString('N')
 [void](Must @('push',$MotionBinary,$remote) 'stage probe' 4096 10000)
 $r=Shell ("chmod 500 "+$remote+" && sha256sum "+$remote) 'verify staged probe' 512
 Need (($r -split '\s+')[0] -ceq $ExpectedSHA) 'Remote probe SHA mismatch'
 Same $base (Identity)
 Write-Host '真实传感器测试约25秒：持续缓慢转动手机，同时手掌遮住顶部光/距离传感器2秒、移开2秒，交替至少4次。无需晃动或改变气压。'
 Need ((Read-Host '准备好输入 SENSORS 开始（正常物理刺激，无重启/权限更改）') -ceq 'SENSORS') 'Physical sample not authorized'
 $launched=$true
 $run=Call @('shell',$remote) 131072 55000
 $remoteExited=(!$run.Timeout -and $run.Drain -and !$run.Truncated -and $run.ActualExitCode -ge 0)
 Need $remoteExited 'Motion exit/drain unverified; stop without retry'
 Same $base (Identity)
 $parsed=Parse-Samples $run.Output
 $result['samples']=$parsed
 Need ($parsed.complete -and !$parsed.transport_or_data_fault -and @([int]0,[int]4) -contains $run.Code) "Motion transport/data fault rc=$($run.Code)"
 $result.physical=if($parsed.physical6_both){'VERIFIED'}else{'UNPROVEN_OR_STIMULUS_MISSED'}
 $result.uncal=if($parsed.uncal3_both){'VERIFIED'}else{'UNPROVEN_OR_STIMULUS_MISSED'}
 $result.fusion=if($parsed.fusion5_both){'VERIFIED'}else{'UNPROVEN_OR_STIMULUS_MISSED'}
 [void](Shell ("rm -f "+$remote+" && test ! -e "+$remote) 'exact probe cleanup' 512)
 $remote='';$transportOK=$true
 # Separate framework brightness check. A user setting OFF is never a
 # sensor failure and never a reason by itself to stop Venus.
 if($ObserveDisplayAls){try{
  $first=Display-Snapshot
  if($first.mode -ceq '0'){$result.auto_brightness='MODE_OFF';$result['display_initial']=$first}
  elseif($first.mode -ceq '1'){
   Write-Host '自动亮度诊断：保持系统原设置和亮度滑杆不变。先手掌遮光，保持屏幕亮着；输入 DARK 后维持10秒。'
   if((Read-Host '准备好输入 DARK') -ceq 'DARK'){
    Start-Sleep -Seconds 10;$dark=Display-Snapshot
    Write-Host '移开手掌，让传感器朝明亮的室内光源，维持10秒；不要用强光直照眼睛。'
    if((Read-Host '准备好输入 LIGHT') -ceq 'LIGHT'){
     Start-Sleep -Seconds 10;$light=Display-Snapshot
     $result['display_dark']=$dark;$result['display_light']=$light;$result.auto_brightness=Compare-Display $dark $light
    }else{$result.auto_brightness='UNPROVEN_STIMULUS_SKIPPED'}
   }else{$result.auto_brightness='UNPROVEN_STIMULUS_SKIPPED'}
  }else{$result.auto_brightness='UNPROVEN'}
 } catch {$result.auto_brightness='UNPROVEN_DISPLAY_READ'}}
 Same $base (Identity)
 $result.status='COLLECTED';$result.reason='complete_native_motion_and_passive_UI_check'
}catch{$result.reason=$_.Exception.Message;$result.status='STOP'}
finally{
 if($remote -and (!$launched -or $remoteExited)){
  try{Same $base (Identity);[void](Shell ("rm -f "+$remote+" && test ! -e "+$remote) 'cleanup own probe' 512);$remote=''}catch{$result.status='STOP';$result.reason='OWN_PROBE_CLEANUP_UNVERIFIED'}
 }
 if($remote){$result['remote_retained']=$remote}
 $sha.Dispose();$guard.Dispose()
 $result['transport_ok']=$transportOK;$result['same_identity']=$base;$result['specialized']='NOT_TESTED'
 $result|ConvertTo-Json -Depth 12|Set-Content -LiteralPath (Join-Path $OutputDir 'motion-and-als.json') -Encoding UTF8
 Write-Host "Physical6=$($result.physical); Uncal3=$($result.uncal); Fusion5=$($result.fusion); UI AutoBrightness=$($result.auto_brightness); Specialized=NOT_TESTED"
}
if($result.status -eq 'STOP'){exit 5}
if($result.physical -ne 'VERIFIED' -or $result.uncal -ne 'VERIFIED' -or $result.fusion -ne 'VERIFIED'){exit 4}
exit 0
