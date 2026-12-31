# Windows PowerShell 5.1+. Experimental R12 camera diagnostics; no flashing,
# automatic app launches, image/video capture, settings or permission changes.
# User must close camera apps before starting. No adb root or installation.
[CmdletBinding()]
param(
    [Parameter(Mandatory=$true)][ValidatePattern('^[A-Za-z0-9][A-Za-z0-9_.:-]*$')][string]$Serial,
    [switch]$AllowAdbRoot,
    [switch]$ProcessedProof,
    [ValidatePattern('^[a-f0-9]{64}$')][string]$ExpectedYuvApkSHA,
    [string]$OutputDir
)
$ErrorActionPreference='Stop'
# Source template is fail closed until release integrator pins Common, the
# exact deployed camera core and whether this boot explicitly opted into SOF.
$commonSha='__R12_CAMERA_COMMON_SHA256__'
$cameraCoreSha='__R12_CAMERA_CORE_SHA256__'
$syncExpected='__R12_CAMERA_SYNC_MODE__'
$reviewedOldCore='78a3875103361d03bf6ae0d3d89846a609d350c7d658703f17b2148ce14392b0'
$reviewedAgcCore='aa68808681fd3faea2f22423925bf0647bb219c323a45a076a0411c4b1792f58'
if($commonSha -cnotmatch '^[0-9a-f]{64}$' -or ($cameraCoreSha -cne $reviewedOldCore -and $cameraCoreSha -cne $reviewedAgcCore) -or $syncExpected -cnotmatch '^(N|Y|ABSENT)$'){throw 'UNFINALIZED R12 camera source template'}
if($syncExpected -ceq 'Y' -and $cameraCoreSha -cne $reviewedAgcCore){throw 'SOF opt-in requires exact reviewed checked AGC libcamera core'}
if(!$ProcessedProof -or $AllowAdbRoot -or $ExpectedYuvApkSHA -cne '5dd73a80b2ab84c6b719a92045adff0c28cb12975fa8243e7668fb252fb1ac03'){throw 'Only exact reviewed processed Camera2 proof, existing root, no adb restart'}
$commonPath=Join-Path $PSScriptRoot 'Common.ps1'
if((Get-FileHash -LiteralPath $commonPath -Algorithm SHA256).Hash.ToLowerInvariant() -cne $commonSha){throw 'Common.ps1 digest mismatch'}
. $commonPath
$release=Get-ReleaseLock
if($release.kernel_release -cne '6.18.39-4k-g3dd93d5f1d92-dirty-f25-r12-ssc-venus'){throw 'Not the exact R12 release'}
Remove-Item Env:ANDROID_SERIAL -ErrorAction SilentlyContinue
$script:AdbPath=Join-Path (Split-Path -Parent $script:PackageRoot) 'adb.exe'
if (!(Test-Path -LiteralPath $script:AdbPath -PathType Leaf)) { throw 'Use platform-tools with adb.exe one directory above the R12 kit.' }
$script:AdbPath=(Resolve-Path -LiteralPath $script:AdbPath).ProviderPath
$script:Device=$Serial
$script:Clock=[Diagnostics.Stopwatch]::StartNew()
$script:InCleanup=$false
$script:HardDeadline=120000
$script:WorkDeadline=90000
$destination=$script:PackageRoot
if($OutputDir){if(Test-Path -LiteralPath $OutputDir){throw 'Camera output directory must be new'};[void](New-Item -ItemType Directory -Path $OutputDir);$destination=[IO.Path]::GetFullPath($OutputDir)}
$script:OutputPath=Join-Path $destination ('Flame-R12-Camera-'+(Get-Date -Format 'yyyyMMdd-HHmmss')+'-'+[guid]::NewGuid().ToString('N').Substring(0,6)+'.txt')
$script:OutFile=[IO.StreamWriter]::new([IO.File]::Open($script:OutputPath,[IO.FileMode]::CreateNew,[IO.FileAccess]::Write,[IO.FileShare]::Read),[Text.UTF8Encoding]::new($false))
$script:OutFile.AutoFlush=$true
function Record([string]$Line) { $script:OutFile.WriteLine($Line) }
function Say([string]$Line) { Write-Host $Line; Record $Line }
function LeftMs { if($script:InCleanup){return [Math]::Max(0,$script:HardDeadline-$script:Clock.ElapsedMilliseconds)};return [Math]::Max(0,$script:WorkDeadline-$script:Clock.ElapsedMilliseconds) }

# PS5.1 has no Process.ArgumentList or WaitForExitAsync. A small C# pump
# retains bounded head/tail bytes for each stream, drains them concurrently,
# avoids deadlocks and never waits indefinitely on a blocked child or pipe.
if (-not ('FlameR12Bounded.Job' -as [type])) {
Add-Type -Language CSharp -TypeDefinition @'
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Text;
using System.Threading.Tasks;
namespace FlameR12Bounded {
 public sealed class Bounded {
  private readonly byte[] first, tail; private int firstLen, tailLen, next;
  private long total; private readonly object gate=new object();
  public Bounded(int n){if(n<256) throw new ArgumentException("cap");first=new byte[n/2];tail=new byte[n-n/2];}
  public void Put(byte[] data,int n){lock(gate){for(int i=0;i<n;i++){
    total++;if(firstLen<first.Length){first[firstLen++]=data[i];continue;}
    tail[next]=data[i];next=(next+1)%tail.Length;if(tailLen<tail.Length)tailLen++;
  }}}
  public long Total { get {lock(gate){return total;}} }
  public string Text(){lock(gate){using(var m=new MemoryStream()){
   m.Write(first,0,firstLen);long omitted=total-firstLen-tailLen;
   if(omitted>0){var marker=Encoding.UTF8.GetBytes("\n[... "+omitted+" bytes omitted ...]\n");m.Write(marker,0,marker.Length);}
   int start=tailLen==tail.Length?next:0;int end=Math.Min(tailLen,tail.Length-start);
   m.Write(tail,start,end);if(tailLen>end)m.Write(tail,0,tailLen-end);
   return Encoding.UTF8.GetString(m.ToArray());
  }}}
 }
 public sealed class Result {
  public int Code;public bool Timeout,Stopped,DrainComplete;
  public long OutBytes,ErrBytes;public string Out,Err;
 }
 public sealed class Job {
  private readonly Process p;private readonly Bounded o,e;private readonly Task ot,et;
  private bool ended;
  private static void Pump(Stream s,Bounded b){try{byte[] x=new byte[8192];int n;while((n=s.Read(x,0,x.Length))>0)b.Put(x,n);}catch(IOException){}catch(ObjectDisposedException){}}
  public Job(string exe,string args,int cap){
   o=new Bounded(cap);e=new Bounded(Math.Min(cap,16384));
   var psi=new ProcessStartInfo(exe,args);psi.UseShellExecute=false;psi.CreateNoWindow=true;
   psi.RedirectStandardOutput=true;psi.RedirectStandardError=true;psi.RedirectStandardInput=true;
   psi.EnvironmentVariables.Remove("ANDROID_SERIAL");p=Process.Start(psi);p.StandardInput.Close();
   var os=p.StandardOutput.BaseStream;var es=p.StandardError.BaseStream;
   ot=Task.Factory.StartNew(()=>Pump(os,o),TaskCreationOptions.LongRunning);
   et=Task.Factory.StartNew(()=>Pump(es,e),TaskCreationOptions.LongRunning);
  }
  public bool Alive { get { try{return !p.HasExited;}catch{return false;} } }
  public Result End(int ms,bool stop){
   if(ended)throw new InvalidOperationException("Ended");ended=true;
   bool timeout=false;int code=-996;bool drained=false;
   try {
    if(stop&&!p.HasExited){try{p.Kill();}catch(InvalidOperationException){}catch(System.ComponentModel.Win32Exception){}}
    if(!p.WaitForExit(Math.Max(1,ms))){timeout=true;try{p.Kill();}catch(InvalidOperationException){}catch(System.ComponentModel.Win32Exception){}p.WaitForExit(500);}
    if(p.HasExited)code=p.ExitCode;
    try{drained=Task.WaitAll(new Task[]{ot,et},500);}catch(AggregateException){}
    return new Result{Code=timeout?-997:code,Timeout=timeout,Stopped=stop,DrainComplete=drained,OutBytes=o.Total,ErrBytes=e.Total,Out=o.Text(),Err=e.Text()};
   } finally {p.Dispose();}
  }
 }
}
'@
}
function Start-AdbJob([string[]]$Argv,[int]$Cap=16384,[switch]$NoTarget) {
    if (!$NoTarget) {$Argv=@('-s',$script:Device)+@($Argv)}
    # All remote commands below are fixed strings or internally generated safe
    # GUIDs. Common's process argument quoting refuses control/double quotes.
    $params=(@($Argv|ForEach-Object{Quote-ProcessArg $_}) -join ' ')
    return [FlameR12Bounded.Job]::new($script:AdbPath,$params,$Cap)
}
function Call-Adb([string[]]$Argv,[int]$Ms=3000,[int]$Cap=16384,[switch]$NoTarget) {
    $left=LeftMs;if($left -lt 150){throw 'Overall test time budget exhausted.'}
    $j=Start-AdbJob $Argv $Cap -NoTarget:$NoTarget
    return $j.End([int][Math]::Min($Ms,$left),$false)
}
function Shell([string]$Command,[int]$Ms=3000,[int]$Cap=16384) { return Call-Adb @('shell',$Command) $Ms $Cap }
function Need([bool]$Condition,[string]$Why) {if(!$Condition){throw $Why}}
function Verify-Transport {
    $x=Call-Adb @('devices') 4000 8192 -NoTarget
    Need ($x.Code -eq 0) 'ADB devices query failed.'
    $p='(?m)^'+[regex]::Escape($script:Device)+'\s+device\s*$'
    Need ([regex]::Matches($x.Out,$p).Count -eq 1) 'Exact requested ADB serial is not online/authorized.'
}
function Get-DeviceState([string]$Stage) {
    $r=Shell 'printf BOOT_ID=; cat /proc/sys/kernel/random/boot_id; printf UPTIME=; read first rest < /proc/uptime; echo $first; printf PID=; pidof system_server; printf UID=; id -u; printf DOMAIN=; id -Z; printf SELINUX=; getenforce; printf PRODUCT=; getprop ro.product.device; printf SLOT=; getprop ro.boot.slot_suffix; printf BOOT=; getprop sys.boot_completed; printf RELEASE=; uname -r' 4500 4096
    Need ($r.Code -eq 0 -and $r.DrainComplete) "Device state read failed ($Stage)."
    $s=@{}
    foreach($line in ($r.Out -split '\r?\n')) {if($line -cmatch '^([A-Z_]+)=(.*)$'){Need (!$s.ContainsKey($Matches[1])) 'Duplicate device state field.';$s[$Matches[1]]=$Matches[2].Trim()}}
    foreach($k in @('BOOT_ID','UPTIME','PID','UID','DOMAIN','SELINUX','PRODUCT','SLOT','BOOT','RELEASE')) {Need ($s.ContainsKey($k) -and $s[$k]) "Missing state field $k ($Stage)."}
    Need ($s.BOOT_ID -cmatch '^[0-9a-f-]{36}$' -and $s.PID -cmatch '^\d+$' -and $s.UID -cmatch '^\d+$' -and $s.UPTIME -cmatch '^\d+(\.\d+)?$') 'Invalid boot/process/time identity.'
    Need ($s.SELINUX -ceq 'Enforcing' -and $s.PRODUCT -ceq 'flame' -and $s.SLOT -in @('b','_b') -and $s.BOOT -eq '1' -and $s.RELEASE -ceq $release.kernel_release) 'Wrong device/slot/kernel, boot incomplete or SELinux not Enforcing; STOP.'
    $out=[pscustomobject]@{BootId=$s.BOOT_ID;Uptime=[double]::Parse($s.UPTIME,[Globalization.CultureInfo]::InvariantCulture);PID=[int]$s.PID;UID=[int]$s.UID;Domain=$s.DOMAIN;SELinux=$s.SELINUX;Slot=$s.SLOT;Release=$s.RELEASE}
    Record ('STATE '+$Stage+' '+($out|ConvertTo-Json -Compress));return $out
}
function Verify-ProcessedApk {
    $x=Shell 'pm path org.flame.yuvprobe' 2500 1024
    Need ($x.Code -eq 0 -and $x.DrainComplete) 'Preinstall the reviewed Flame YUV Proof APK; no automatic installation.'
    $paths=@($x.Out.Trim() -split '\r?\n')
    Need ($paths.Count -eq 1 -and $paths[0] -cmatch '^package:(/data/app/[A-Za-z0-9_./~=-]+/base\.apk)$') 'Exact single installed YUV proof APK not identified'
    $apk=$Matches[1]
    $h=Shell ("sha256sum "+$apk) 3000 1024
    $parts=@($h.Out.Trim() -split '\s+')
    Need ($h.Code -eq 0 -and $h.DrainComplete -and $parts.Count -ge 2 -and $parts[0] -ceq $ExpectedYuvApkSHA -and $parts[1] -ceq $apk) 'Installed YUV proof APK hash mismatch; no camera action'
    Record ("YUV_APK_SHA256 "+$parts[0])
}
function Processed-Result([string]$Log,$Baseline){
    # Only fresh current-release app BEGIN, and matching PID evidence from same one-tap run.
    if(!$Log -or $Log -match '\[\.\.\. \d+ bytes omitted \.\.\.\]'){return 'UNPROVEN_LOG_MISSING_OR_TRUNCATED'}
    $rows=@()
    foreach($line in ($Log -split '\r?\n')){
        $m=[regex]::Match($line,'^\d{2}-\d{2}\s+\d{2}:\d{2}:\d{2}\.\d+\s+(\d+)\s+\d+\s+[VDIWEF]\s+FlameYuvProof\s*:\s*(.*)$')
        if($m.Success){$rows+=[pscustomobject]@{PID=$m.Groups[1].Value;Message=$m.Groups[2].Value}}
    }
    $prefix='^BEGIN device=flame kernel='+[regex]::Escape($release.kernel_release)+' elapsed_ns=(\d+) no_codec_create=true no_raw_advertise=true$'
    $begins=@()
    for($i=0;$i -lt $rows.Count;$i++){
        $m=[regex]::Match($rows[$i].Message,$prefix)
        if($m.Success -and [long]$m.Groups[1].Value -ge [long]($Baseline.Uptime*1000000000)){$begins+=@($i)}
    }
    if($begins.Count -ne 1){return 'UNPROVEN_FRESH_SINGLE_BEGIN'}
    $ix=[int]$begins[0];$testPid=$rows[$ix].PID
    $frame=-1;$cleanup=-1;$pass=-1
    for($i=$ix+1;$i -lt $rows.Count;$i++){
        $row=$rows[$i]
        if($row.PID -cne $testPid){continue}
        if($row.Message -match '^YUV_(?:PROOF|CLEANUP)_UNPROVEN'){return 'UNPROVEN_APP_REPORTED_FAILURE'}
        if($row.Message -match '^YUV_REAL_FRAME_EVIDENCE_PASS\b.* cleanup=pending$'){if($frame -ge 0){return 'UNPROVEN_DUPLICATE_FRAME_PROOF'};$frame=$i}
        if($row.Message -ceq 'YUV_CLEANUP_COMPLETE'){if($cleanup -ge 0){return 'UNPROVEN_DUPLICATE_CLEANUP'};$cleanup=$i}
        $m=[regex]::Match($row.Message,'^YUV_PROOF_PASS reason=\S+ matched=(\d+) textured=(\d+) span_ms=(\d+) scene_changed=true capture_started=(\d+) capture_failed=0 framework_timestamp_matching_only=true physical_SOE_unproven=true cleanup=complete$')
        if($m.Success){
            if($pass -ge 0 -or [int]$m.Groups[1].Value -lt 8 -or [int]$m.Groups[2].Value -lt 4 -or [long]$m.Groups[3].Value -lt 500){return 'UNPROVEN_FRAME_COUNTS'}
            $pass=$i
        }
    }
    if($frame -gt $ix -and $cleanup -gt $frame -and $pass -gt $cleanup){return 'PASS_PROCESSED_CAMERA2'}
    return 'UNPROVEN_REAL_FRAME_OR_CLOSE_CALLBACK'
}
function Same-Boot($Before,$After,[string]$Stage) {
    Need ($Before.BootId -ceq $After.BootId -and $Before.PID -eq $After.PID -and $After.Uptime -ge $Before.Uptime -and $Before.Release -ceq $After.Release -and $After.SELinux -ceq 'Enforcing') "Boot or system_server identity changed ($Stage); results not accepted."
}
$expectedPayloads=[ordered]@{
 '/vendor/lib64/hw/camera.msmnile.so'='f2b6f7dca9b45b0bf0ac0b51882dd4c8854e10db364876f8a4b749e7d8a4766d';
 '/vendor/lib64/libcamera.so'=$cameraCoreSha;
 '/vendor/lib64/libcamera-base.so'='db0dc3c0e01431a284ca9d7391bf16df654e0162b7838582a378af563c0df29d';
 '/vendor/lib64/libcamera/ipa/ipa_soft_simple.so'='5fa51c1a734ce33f13204b299e4a19893c6187f3b62c4cac0c6538b6b4b2ab5e';
 '/vendor/lib64/libcamera/ipa/ipa_soft_simple.so.sign'='0e1e9fc495b38e837cfa345e05e94fe8c23d361907dd11708d02740a7c839214';
 '/vendor/lib64/libcrypto.so'='ba2c136138784fbd59f5f3e8eae3a2af510ff3777ff4fb43c1b4bf92ccf5b73e';
 '/vendor/lib64/libc++_shared.so'='f9992c4ba6b7c5a716e3a202fceb1ce029d6a2b0605838ac6b3219f489dd7970';
 '/vendor/lib64/libflame_mapper5.so'='6564be5d84346feb7cb7b76638e34fb4969b98feb0645504810b430b68970659';
 '/vendor/lib64/libminigbm_gralloc.so'='a1f6bcccddb85e908cd0b3cbe47ff00713a15af0678810091e8a7a3671fe611b';
 '/vendor/etc/media_codecs_c2.xml'='28ad29fa078bb370ad29764c2dbb74c4e4df0bfc7348333335e21f6a9e5b9b7d'
}
function Verify-Payloads([string]$Stage) {
    $r=Shell ('sha256sum '+($expectedPayloads.Keys -join ' ')) 4500 8192
    $found=@{}
    foreach($line in ($r.Out -split '\r?\n')) {if($line -cmatch '^([0-9a-f]{64})\s+(/vendor/[^\s]+)\s*$' -and $expectedPayloads.Contains($Matches[2])){Need (!$found.ContainsKey($Matches[2])) 'Duplicate actual payload hash.';$found[$Matches[2]]=$Matches[1]}}
    foreach($k in $found.Keys){Need ($found[$k] -ceq $expectedPayloads[$k]) "Unexpected actual vendor SHA for $k; STOP.";Record ('SHA '+$found[$k]+' '+$k)}
    if($r.Code -ne 0 -or !$r.DrainComplete -or $found.Count -ne $expectedPayloads.Count){Record "HASH_UNPROVEN stage=$Stage visible=$($found.Count)/$($expectedPayloads.Count)";return $false}
    return $true
}
# No synthetic allocator, remote file push, installation or adb root in R12.
$script:TracePath='';$script:TraceActive=$false;$script:TraceCleanupOK=$true;$script:TraceReadOK=$false
function Start-R12Trace {
    $base=''
    foreach($candidate in @('/sys/kernel/tracing','/sys/kernel/debug/tracing')){
        $r=Shell ('test -d '+$candidate+'/instances && test -f '+$candidate+'/events/camss_flame/rdi_timing/enable') 1200 512
        if($r.Code -eq 0){$base=$candidate;break}
    }
    if(!$base){Record 'TRACE_UNPROVEN: tracefs/event unavailable in current domain.';return $false}
    $script:TracePath=$base+'/instances/flame_r12_camera_'+[guid]::NewGuid().ToString('N')
    $r=Shell ('test ! -e '+$script:TracePath) 1500 512
    if($r.Code -ne 0){Record 'TRACE_UNPROVEN: unique instance path already exists or inaccessible.';$script:TracePath='';return $false}
    $r=Shell ('mkdir '+$script:TracePath) 2500 512
    if($r.Code -ne 0){Record 'TRACE_UNPROVEN: create isolated instance failed; cleanup only our checked-absent GUID path.';return $false}
    $i=$script:TracePath
    $r=Shell ('test -f '+$i+'/events/camss_flame/rdi_timing/enable && echo 0 > '+$i+'/tracing_on && echo 128 > '+$i+'/buffer_size_kb && echo 1 > '+$i+'/events/camss_flame/rdi_timing/enable && echo 1 > '+$i+'/tracing_on') 3500 1024
    if($r.Code -ne 0){Record 'TRACE_UNPROVEN: event setup failed.';return $false}
    $script:TraceActive=$true;Record 'TRACE_ON: isolated instance, only camss_flame/rdi_timing.';return $true
}
function End-R12Trace {
    if(!$script:TracePath){return ''}
    $i=$script:TracePath;$text=''
    # Never clear, enable or disable global tracing. Only our unique instance.
    try{
        $r=Shell ('if test -d '+$i+'; then echo 0 > '+$i+'/tracing_on; a=$?; echo 0 > '+$i+'/events/camss_flame/rdi_timing/enable; b=$?; test $a -eq 0 && test $b -eq 0 && test $(cat '+$i+'/tracing_on) -eq 0 && test $(cat '+$i+'/events/camss_flame/rdi_timing/enable) -eq 0; fi') 2500 1024
        if($r.Code -ne 0){$script:TraceCleanupOK=$false;Record 'TRACE_CLEANUP warning: instance stop/disable/readback failed.'}
        if($script:TraceActive){$r=Shell ('cat '+$i+'/trace') 4000 393216;$text=$r.Out;$script:TraceReadOK=($r.Code -eq 0 -and $r.DrainComplete);Record "TRACE_READ status=$($r.Code) bytes=$($r.OutBytes) drain=$($r.DrainComplete)"}
    } finally {
        try{$r=Shell ('if test -d '+$i+'; then rmdir '+$i+'; fi') 2500 1024;if($r.Code -eq 0){$script:TracePath='';$script:TraceActive=$false}else{$script:TraceCleanupOK=$false;Record 'TRACE_CLEANUP warning: isolated instance removal failed.'}}catch{$script:TraceCleanupOK=$false;Record 'TRACE_CLEANUP warning: device unavailable; isolated instance may remain until RAM reboot.'}
    }
    return $text
}
# Preserve representative complete relevant crashes only. Other app stacks are
# discarded from memory, not persisted in the user-facing log.
function Relevant-Crashes([string]$Text) {
    $active=@{};$first=@{};$last=@{};$counts=@{}
    function Save-Block($Block) {
        if($null -eq $Block -or !$Block.Package){return}
        $pkg=$Block.Package;if(!$counts.ContainsKey($pkg)){$counts[$pkg]=0};$counts[$pkg]++
        $lines=$Block.Lines -join "`n";if(!$first.ContainsKey($pkg)){$first[$pkg]=$lines};$last[$pkg]=$lines
    }
    foreach($line in ($Text -split '\r?\n')) {
        if($line -notmatch '^\s*\d\d-\d\d\s+\d\d:\d\d:\d\d\.\d+\s+(\d+)\s+\d+\s+[VDIWEFS]\s+(AndroidRuntime|DEBUG|libc)\s*:\s*(.*)$'){continue}
        $key=$Matches[1]+':'+$Matches[2];$tag=$Matches[2];$msg=$Matches[3]
        if(($tag -eq 'AndroidRuntime' -and $msg -match '^FATAL EXCEPTION') -or ($tag -eq 'DEBUG' -and $msg -match '^\*\*\* \*\*\*')) {
            if($active.ContainsKey($key)){Save-Block $active[$key]};$active[$key]=[pscustomobject]@{Package='';Lines=@();Bytes=0}
        }
        $name=''
        if($msg -match 'Process:\s*(com\.google\.android\.GoogleCamera|id\.GoogleCamera|org\.protonaosp\.elmyra|com\.google\.oslo)(?=[: ,])'){$name=$Matches[1]}
        elseif($msg -match '>>>\s*(com\.google\.android\.GoogleCamera|id\.GoogleCamera|org\.protonaosp\.elmyra|com\.google\.oslo)(?=[: ])'){$name=$Matches[1]}
        elseif($tag -eq 'libc' -and $msg -match '\((com\.google\.android\.GoogleCamera|id\.GoogleCamera|org\.protonaosp\.elmyra|com\.google\.oslo)\)'){$name=$Matches[1]}
        if($name -and !$active.ContainsKey($key)){$active[$key]=[pscustomobject]@{Package='';Lines=@();Bytes=0}}
        if($active.ContainsKey($key)) {
            $block=$active[$key];if($name){$block.Package=$name}
            # Explicit representative cap, not a claim of complete stack on truncation.
            if($block.Bytes+$line.Length -lt 24000){$block.Lines+= $line;$block.Bytes+=$line.Length}
            elseif($block.Bytes -lt 24000){$block.Lines+= '[stack cap exceeded]';$block.Bytes=24000}
        }
    }
    foreach($block in $active.Values){Save-Block $block}
    $out=@()
    foreach($pkg in ($counts.Keys|Sort-Object)){$out+= "CRASH $pkg count=$($counts[$pkg]) representative_first";$out+=$first[$pkg];if($last[$pkg] -cne $first[$pkg]){$out+='representative_last';$out+=$last[$pkg]}}
    return $out -join "`n"
}
function Read-Numbers([string]$Line,[string[]]$Keys) {
    $d=@{};foreach($n in [regex]::Matches($Line,'([A-Za-z][A-Za-z0-9_]*)=(-?\d+)\b')){try{if($d.ContainsKey($n.Groups[1].Value)){return $null};$d[$n.Groups[1].Value]=[long]$n.Groups[2].Value}catch{return $null}}
    foreach($k in $Keys){if(!$d.ContainsKey($k)){return $null}};return $d
}
function Verify-SyncMode {
    # Actual built-in load-only parameter: read-only observation, no sysfs
    # writes, unbinds, module reload, bootarg edits or second boot.
    $p='/sys/module/qcom_camss/parameters/flame_csid_frame_sync'
    $r=Shell ('if test -f '+$p+'; then cat '+$p+'; else echo ABSENT; fi') 2000 512
    Need ($r.Code -eq 0 -and $r.DrainComplete -and $r.Out.Trim() -cmatch '^(N|Y|ABSENT)$') 'Cannot read exact physical frame-sync parameter'
    $actual=$r.Out.Trim()
    Need ($actual -ceq $syncExpected) 'Actual frame-sync boot mode does not match reviewed package'
    Record ('CAMERA_FRAME_SYNC_MODE '+$actual)
}
function Summarize-PhysicalSync([string]$Trace,[string]$Mode) {
    if($Mode -cne 'Y'){return 'NOT_ENABLED'}
    if(!$script:TraceReadOK -or !$Trace -or $Trace -match '\[\.\.\. \d+ bytes omitted \.\.\.\]'){return 'UNPROVEN_TRACE_MISSING'}
    [long]$last=-1;[long]$lastEof=0;[long]$syncRows=0
    foreach($line in ($Trace -split '\r?\n')){
        if($line -notmatch 'rdi_timing:'){continue}
        $t=Read-Numbers $line @('vfe','line','csid','rdi','seq','pair','framesync','err','vb2_eof_mono','candidate_sof','candidate_eof')
        if($null -eq $t){return 'UNPROVEN_TRACE_SCHEMA'}
        if($t.vfe -ne 0 -or $t.line -ne 0 -or $t.csid -ne 0 -or $t.rdi -ne 0){return 'UNPROVEN_WRONG_ROUTE'}
        if($t.framesync -ne 1 -or $t.err -ne 0 -or $t.pair -notin @(2,5) -or $t.seq -lt 0 -or $t.vb2_eof_mono -le 0 -or $t.candidate_sof -le 0 -or $t.candidate_eof -le $t.candidate_sof){return 'UNPROVEN_LEDGER_FAULT'}
        if($last -ge 0 -and ($t.seq -ne ($last+1) -or $t.candidate_sof -le $lastEof -or $t.candidate_eof -le $lastEof)){return 'UNPROVEN_LEDGER_GAP'}
        if($last -ge 0 -and $t.pair -ne 5){return 'UNPROVEN_LEDGER_RESET'}
        $last=$t.seq;$lastEof=$t.candidate_eof;$syncRows++
    }
    Record "CAMERA_PHYSICAL_FRAME_SYNC_ROWS $syncRows (CSI transport, not optical SOE)"
    if($syncRows -ge 8){return 'PASS_PHYSICAL_CSI_VFE_SEQUENCE_MATCH'}
    return 'UNPROVEN_INSUFFICIENT_LEDGER_FRAMES'
}
function Summarize-Raw([string]$Diag,[string]$Trace,[int]$Synthetic) {
    $raw=@{};$timing=@{};$config=$false;$submitted=0
    foreach($line in ($Diag -split '\r?\n')) {
        if($line -match 'FlameRawDiag configured raw='){$config=$true}
        if($line -match 'FlameRawDiag finished submitted=(\d+)'){$submitted=[Math]::Max($submitted,[int]$Matches[1])}
        if($line -match 'FlameRawDiag paired='){
            $d=Read-Numbers $line @('paired','reqSeq','rawSeq','previewSeq','eofNs','used','samples','invalid10','lowBits','zeros','gainField','expField')
            if($null -ne $d){$raw[("$($d.rawSeq):$($d.eofNs)")]=$d}
        }
    }
    foreach($line in ($Trace -split '\r?\n')) {if($line -match 'rdi_timing:'){
        $t=Read-Numbers $line @('vfe','line','csid','rdi','seq','pair','err','vb2_eof_mono','boot_before','boot_after','counter_before','counter_after','candidate_sof','candidate_eof')
        if($null -ne $t -and $t.vfe -eq 0 -and $t.line -eq 0 -and $t.csid -eq 0 -and $t.rdi -eq 0){$timing[("$($t.seq):$($t.vb2_eof_mono)")]=$t}
    }}
    $distinct=@{};[int]$valid=0;[int]$invalid=0;[int]$matched=0
    foreach($k in $raw.Keys){$d=$raw[$k];if($d.paired -eq 1 -and $d.rawSeq -eq $d.previewSeq -and $d.eofNs -gt 0 -and $d.used -eq 24385536 -and $d.samples -eq 12192768 -and $d.invalid10 -eq 0 -and $d.lowBits -gt 0){
        $valid++;$distinct[[string]$d.rawSeq]=1
        if($timing.ContainsKey($k)){$t=$timing[$k];if($t.pair -eq 5 -and $t.err -eq 0 -and $t.candidate_sof -gt 0 -and $t.candidate_eof -gt $t.candidate_sof -and $t.counter_after -ge $t.counter_before -and $t.boot_after -ge $t.boot_before){$matched++}}
    }else{$invalid++}}
    $transport='UNPROVEN';if($distinct.Count -ge 2){$transport='PASS'}
    $alloc='UNPROVEN_OR_FAIL';if($Synthetic -eq 0){$alloc='PASS'}elseif($Synthetic -eq 3){$alloc='SKIP'}
    return [pscustomobject]@{HiddenConfigured=$config;SubmittedReported=$submitted;DiagnosticRows=$raw.Count;ValidPaired=$valid;DistinctValidSeq=$distinct.Count;Invalid=$invalid;DualTransport=$transport;KernelTraceRows=$timing.Count;ExactSequenceEofContiguousMatches=$matched;SyntheticAllocator=$alloc;SOE='UNPROVEN';AppliedControls='UNPROVEN';RawCapability='OFF';GCam='NOT_ESTABLISHED'}
}

$cameraJob=$null;$crashJob=$null;$diagJob=$null;$yuvJob=$null;$yuvText='';$yuvStatus='NOT_TESTED';$ready=$null;$traceText='';$diagText='';$anchorVerified=$false;$synthetic=3;$before=$null;$rootAttempted=$false;$completed=$false;$stateOK=$false;$collectorOK=$true;$nextGateOK=$false
try {
    Say 'R12 camera diagnostic. Close any camera/recording and finish codec tests before proceeding. No camera or video is launched by this script.'
    Verify-Transport
    $before=Get-DeviceState 'before'
    Need ($before.UID -eq 0 -and $before.Domain -ceq 'u:r:su:s0') 'Existing authorized root debug domain required; no adb restart.'
    $hashes=Verify-Payloads 'ready'
    Need $hashes 'Cannot verify all exact camera vendor payloads; no camera test attempted.'
    Verify-Transport;$ready=Get-DeviceState 'ready';Same-Boot $before $ready 'before camera'
    Verify-ProcessedApk
    Verify-SyncMode
    $traceStarted=Start-R12Trace
    if($syncExpected -ceq 'Y'){Need ($traceStarted -eq $true) 'Physical frame-sync proof requires fresh isolated trace instance before preview'}
    # Exact device-wall-clock anchor excludes stale prior diagnostic/crash rows.
    # If toybox date cannot supply milliseconds, fallback is explicit; only a
    # pair of exact *new trace instance* matches may qualify raw transport.
    $anchor='1';$stamp=Shell 'date ''+%m-%d %H:%M:%S.%3N''' 1800 512
    if($stamp.Code -eq 0 -and $stamp.Out.Trim() -cmatch '^\d{2}-\d{2} \d{2}:\d{2}:\d{2}\.\d{3}$'){$anchor=$stamp.Out.Trim();$anchorVerified=$true;Record ('LOG_START_DEVICE '+$anchor)}
    else{Record 'LOG_ANCHOR_UNVERIFIED: fallback logcat -T 1, distinct fresh kernel trace matches required for transport.'}
    # All live drains are bounded memory and targeted, started before user action.
    $diagJob=Start-AdbJob @('logcat','-b','main','-b','system','-T',$anchor,'-v','threadtime','-e','FlameRawDiag') 65536
    $cameraJob=Start-AdbJob @('logcat','-b','main','-b','system','-T',$anchor,'-v','threadtime','CameraService:I','Camera3-Device:I','CameraDeviceClient:I','CameraProviderManager:I','Camera3-Stream:I','Camera3-OutputStream:I','*:S') 98304
    $crashJob=Start-AdbJob @('logcat','-b','crash','-T',$anchor,'-v','threadtime','AndroidRuntime:E','DEBUG:F','libc:F','*:S') 262144
    if($ProcessedProof){$yuvJob=Start-AdbJob @('logcat','-b','main','-b','system','-T',$anchor,'-v','threadtime','FlameYuvProof:V','*:S') 131072}
    Start-Sleep -Milliseconds 400
    if(!$diagJob.Alive -or !$cameraJob.Alive -or !$crashJob.Alive -or ($ProcessedProof -and !$yuvJob.Alive)){$collectorOK=$false;throw 'Live camera/crash collector failed to start. No manual window.'}
    Say '现在手动打开已安装的 Flame YUV Proof（不是 GCam），点一次测试并正常授权相机，朝有纹理的非隐私物体缓慢移动，等结果后关闭。不要拍照/录影。'
    $span=[int][Math]::Min(35000,(LeftMs));Need ($span -ge 30000) 'Not enough time for processed Camera2 proof window.'
    Start-Sleep -Milliseconds $span
    $completed=$true
    if(!$diagJob.Alive -or !$cameraJob.Alive -or !$crashJob.Alive -or ($ProcessedProof -and !$yuvJob.Alive)){$collectorOK=$false;Record 'COLLECTOR_UNVERIFIED: at least one live log stream ended during manual window.'}
} catch { Say ('STOP: '+$_.Exception.Message) }
finally {
    $script:InCleanup=$true
    try{if($script:TracePath){$traceText=End-R12Trace;foreach($line in ($traceText -split '\r?\n')){if($line -match 'rdi_timing:|bytes omitted'){Record $line}}}}catch{$script:TraceCleanupOK=$false;Record ('Trace cleanup fault: '+$_.Exception.Message)}
    foreach($item in @(@('diag',$diagJob),@('camera',$cameraJob),@('crash',$crashJob),@('yuv',$yuvJob))){
        $j=$item[1];if($null -eq $j){continue};try{$r=$j.End(800,$true);Record "$($item[0]) log bytes=$($r.OutBytes) drain=$($r.DrainComplete)"
            if(!$r.DrainComplete){$collectorOK=$false}
            if($item[0] -eq 'diag'){$diagText=$r.Out;foreach($line in ($r.Out -split '\r?\n')){if($line -match 'FlameRawDiag|bytes omitted'){Record $line}}}
            elseif($item[0] -eq 'yuv'){$yuvText=$r.Out;foreach($line in ($r.Out -split '\r?\n')){if($line -match 'FlameYuvProof|bytes omitted'){Record $line}}}
            elseif($item[0] -eq 'camera'){
                # Counts only, not arbitrary package names, private data or full logs.
                $c=[regex]::Matches($r.Out,'(?im)\bCONNECT\b').Count;$d=[regex]::Matches($r.Out,'(?im)\bDISCONNECT\b').Count;$f=[regex]::Matches($r.Out,'(?im)frames (received|captured)').Count
                Record "CameraService tagged lines CONNECT=$c DISCONNECT=$d frame_messages=$f (not sufficient for RAW pass)"
            }else{if($r.Out -match '\[\.\.\. \d+ bytes omitted \.\.\.\]' -or !$r.DrainComplete){Record 'CRASH_CAPTURE_PARTIAL: bounded capture omitted bytes or drain incomplete; representative stacks may be incomplete.'};$scoped=Relevant-Crashes $r.Out;if($scoped){Record $scoped}}
        }catch{$collectorOK=$false;Record ('Live log stop fault: '+$_.Exception.Message)}
    }
    if($null -ne $before){try{Verify-Transport;$after=Get-DeviceState 'after';Same-Boot $before $after 'after camera';Verify-SyncMode;$stateOK=$true}catch{Record ('STATE_UNSTABLE: '+$_.Exception.Message)}}
    $result=Summarize-Raw $diagText $traceText $synthetic
    if(!$anchorVerified -and $result.ExactSequenceEofContiguousMatches -lt 2){$result.DualTransport='UNPROVEN'}
    if(!$stateOK -or !$completed -or !$collectorOK){$result.DualTransport='UNPROVEN';if($result.SyntheticAllocator -eq 'PASS' -and !$stateOK){$result.SyntheticAllocator='UNPROVEN_OR_FAIL'}}
    if($ProcessedProof -and $null -ne $ready){$yuvStatus=Processed-Result $yuvText $ready;Record ('PROCESSED_CAMERA2 '+$yuvStatus)}
    $syncResult=Summarize-PhysicalSync $traceText $syncExpected
    Record ('CAMERA_FRAME_SYNC_FINAL '+$syncResult)
    $cleanupOK=$script:TraceCleanupOK -and !$script:TracePath
    $nextGateOK=$stateOK -and $completed -and $collectorOK -and $cleanupOK -and $yuvStatus -ceq 'PASS_PROCESSED_CAMERA2' -and ($syncExpected -cne 'Y' -or $syncResult -ceq 'PASS_PHYSICAL_CSI_VFE_SEQUENCE_MATCH')
    if(!$nextGateOK){Record 'CAMERA_PROOF_UNPROVEN: state/window/collector/cleanup or physical proof incomplete; do not repeat automatically.'}
    Record ('SUMMARY '+($result|ConvertTo-Json -Compress));Record ('PROCESSED_PROOF_FINAL '+$yuvStatus);Record "FINAL_STATE stable=$stateOK manual_window_completed=$completed collector_ok=$collectorOK cleanup_ok=$cleanupOK next_gate_allowed=$nextGateOK adb_root_attempted=$rootAttempted elapsed_ms=$($script:Clock.ElapsedMilliseconds)"
    Say ("Dual transport: $($result.DualTransport) | distinct valid frames: $($result.DistinctValidSeq) | exact trace matches: $($result.ExactSequenceEofContiguousMatches) | physical frame sync: $syncResult.")
    Say 'SOE, physically applied controls, calibration, Android RAW and GCam remain unproven. No adb root/unroot, installation or auto retry performed.'
    $script:OutFile.Dispose();Write-Host "Saved report: $script:OutputPath"
}
if(!$nextGateOK){exit 4}
exit 0
