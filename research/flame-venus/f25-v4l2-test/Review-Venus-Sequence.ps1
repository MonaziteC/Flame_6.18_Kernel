#requires -Version 5.1
# Phase-by-phase independent experiment. No fastboot, flash, module load,
# bind/unbind, reset, service restart or security-policy change.
[CmdletBinding()]
param(
 [Parameter(Mandatory=$true)][ValidateSet('KnownBaseline','CandidateBaseline','Enumerated','DecoderReady','Decode','Camera','Recovery')][string]$Phase,
 [Parameter(Mandatory=$true)][ValidatePattern('^[A-Za-z0-9._:-]+$')][string]$Serial,
 [Parameter(Mandatory=$true)][string]$RunDir,
 [Parameter(Mandatory=$true)][string]$PlatformTools,
 [string]$CandidateDir,
 [ValidatePattern('^/dev/video[0-9]{1,3}$')][string]$Device,
 [switch]$AudioOk,
 [switch]$MotionOk,
 [switch]$ReviewedModules,
 [ValidateSet('preview_photo_ok','preview_only','still_failed','not_run')][string]$CameraResult='not_run'
)
$ErrorActionPreference='Stop';Set-StrictMode -Version Latest
$RunDir=[IO.Path]::GetFullPath($RunDir)
[void](New-Item -ItemType Directory -Force -Path $RunDir)
$Adb=Join-Path ([IO.Path]::GetFullPath($PlatformTools)) 'adb.exe'
if(-not(Test-Path -LiteralPath $Adb -PathType Leaf)){throw 'platform-tools adb.exe not found'}
$run=Join-Path $RunDir ((Get-Date -Format 'yyyyMMdd-HHmmss')+'-'+$Phase+'-'+[guid]::NewGuid().ToString('N').Substring(0,6))
[void](New-Item -ItemType Directory -Path $run)
$statepath=Join-Path $RunDir 'state.json'
$state=$null;if(Test-Path -LiteralPath $statepath){$state=Get-Content -LiteralPath $statepath -Raw|ConvertFrom-Json}
$script:n=0
function Arg([string]$v){if($v.Contains('"')){throw 'Argument contains double quote'};return '"'+($v -replace '(\\+)$','$1$1')+'"'}
function A([string[]]$AdbArgs,[string]$Name,[int]$Seconds=12,[switch]$Optional){
 $script:n++;$prefix=Join-Path $run ("{0:D3}-{1}" -f $script:n,$Name)
 $si=New-Object Diagnostics.ProcessStartInfo;$si.FileName=$Adb
 $si.Arguments=((@('-s',$Serial)+$AdbArgs|ForEach-Object{Arg $_}) -join ' ')
 $si.UseShellExecute=$false;$si.CreateNoWindow=$true;$si.RedirectStandardOutput=$true;$si.RedirectStandardError=$true
 $p=[Diagnostics.Process]::Start($si);$o=$p.StandardOutput.ReadToEndAsync();$e=$p.StandardError.ReadToEndAsync()
 $done=$p.WaitForExit(1000*$Seconds)
 if(-not $done){try{$p.Kill();[void]$p.WaitForExit(2000)}catch{}}
 $txt=if($o.IsCompleted){$o.Result}else{''};$err=if($e.IsCompleted){$e.Result}else{''}
 $txt|Set-Content -LiteralPath "$prefix.stdout.txt" -Encoding UTF8;$err|Set-Content -LiteralPath "$prefix.stderr.txt" -Encoding UTF8
 $code=if($done){$p.ExitCode}else{124};$p.Dispose()
 if(-not $Optional -and $code -ne 0){throw "$Name rc=$code; local logs $run"}
 return [pscustomobject]@{Code=$code;Text=[string]$txt;Err=[string]$err}
}
function Read-Device([string]$Command,[string]$Name,[int]$Sec=10){return (A @('shell',$Command) $Name $Sec).Text.Trim()}
function Check([bool]$Ok,[string]$Why){if(-not $Ok){throw $Why}}
function Require-Stage([string]$Previous,[switch]$SameBoot){
 Check ($null -ne $state -and $state.stage -eq $Previous) "Required previous phase: $Previous. Do not skip/repeat a failed phase."
 if($SameBoot){Check ($state.boot_id -eq $boot -and $state.kernel -eq $kernel) 'Experimental boot changed; no progression allowed'}
}
function Save([string]$Stage,[string]$LockHash=''){
 [ordered]@{stage=$Stage;boot_id=$boot;kernel=$kernel;candidate_lock_sha256=$LockHash;utc=(Get-Date).ToUniversalTime().ToString('o');logs=$run}|ConvertTo-Json|Set-Content -LiteralPath $statepath -Encoding UTF8
}
function Hash-Require([string]$Path,[string]$Sha){
 Check ($Sha -match '^[0-9a-fA-F]{64}$') "Missing reviewed hash: $Path"
 Check (Test-Path -LiteralPath $Path -PathType Leaf) "Missing artifact: $Path"
 Check ((Get-FileHash -Algorithm SHA256 -LiteralPath $Path).Hash -ieq $Sha) "Artifact hash mismatch: $Path"
}
function Snapshot([string]$Label){
 Write-Host "Read-only $Label evidence."
 foreach($pair in @(@('dmesg','dmesg'),@('boot','cat /proc/sys/kernel/random/boot_id'),@('modules','cat /proc/modules'),@('interrupts','cat /proc/interrupts'),@('video','ls -lZ /dev/video*'),@('audio','dumpsys -t 8 media.audio_flinger'),@('sensorservice','dumpsys -t 8 sensorservice'),@('codec','dumpsys -t 8 media.codec'),@('camera','dumpsys -t 8 media.camera'),@('hfi','cat /sys/bus/platform/devices/aa00000.video-codec/flame_status'),@('pstore-names','ls -1 /sys/fs/pstore'))){
   [void](A @('shell',$pair[1]) "$Label-$($pair[0])" 12 -Optional)
 }
}
function Preserve-Pstore{
 $r=A @('shell','ls -1 /sys/fs/pstore') 'pstore-list' 8 -Optional
 if($r.Code -eq 0){
   foreach($file in ($r.Text -split '\r?\n')){
     $file=$file.Trim()
     if($file -match '^(?:dmesg|console)-ramoops[A-Za-z0-9_.-]*$'){
       [void](A @('pull',"/sys/fs/pstore/$file",(Join-Path $run $file)) "pstore-$file" 12 -Optional)
     }
   }
 }
}
function Known-Kit{
 $r7=Join-Path $PlatformTools 'Flame-R7'
 Hash-Require (Join-Path $r7 'kit\1-loader.img') '0d59ef26bbf70e63d68a53dd1d30cab0590c1a7315c6183d2a0a216bb731badc'
 Hash-Require (Join-Path $r7 'kit\2-ram.img') '4bdd74448adb1ab9a36cabdadeaf0f81efa1ce8c84d71b1c598c11f25cdeb5c8'
 Check (Test-Path -LiteralPath (Join-Path $r7 '02-Boot-R7.cmd')) 'Actual R7 kit boot entry missing'
 $r8=Join-Path $PlatformTools 'Flame-R8\02-Boot-R8.cmd'
 if(Test-Path -LiteralPath $r8){Check ((Get-Content -LiteralPath $r8 -Raw).Contains('..\Flame-R7\kit\Probe.ps1')) 'R8 does not reference exact R7 RAM kit'}
}
function Candidate-Lock{
 Check (-not [string]::IsNullOrEmpty($CandidateDir)) 'No reviewed independent experimental kit exists yet; source review only.'
 $path=Join-Path $CandidateDir 'candidate-lock.json'
 Check (Test-Path -LiteralPath $path) 'candidate-lock.json missing; never use R7 or sample manifest as experiment'
 $m=Get-Content -LiteralPath $path -Raw|ConvertFrom-Json
 Check ($m.schema -eq 1 -and $m.reviewed -eq $true -and $m.dt_mode -ceq 'direct-disabled' -and @('192','456') -contains [string]$m.profile) 'Candidate not independently reviewed/direct/one-profile'
 Check ($m.kernel_release -match '^[A-Za-z0-9._+-]+$' -and $m.kernel_release -notmatch 'f25-r[78]$') 'Not a distinct experimental kernel release'
 Check ($m.remote_module_dir -match '^/data/local/tmp/flame-venus-[A-Za-z0-9_.-]+$') 'Unsafe or missing reviewed module staging path'
 $paths=@('kit/1-loader.img','kit/2-ram.img','kit/Probe.ps1','direct.candidate.dtb','modules/flame_venus_gate.ko','modules/venus-core.ko','modules/venus-dec.ko','module-abi.txt')
 Check (@($m.files.PSObject.Properties).Count -eq $paths.Count) 'Unexpected candidate manifest entries'
 foreach($p in $paths){$entry=$m.files.PSObject.Properties[$p];Check ($null -ne $entry) "Missing lock: $p";Hash-Require (Join-Path $CandidateDir $p) ([string]$entry.Value)}
 Check ($m.files.PSObject.Properties['kit/2-ram.img'].Value -ine '4bdd74448adb1ab9a36cabdadeaf0f81efa1ce8c84d71b1c598c11f25cdeb5c8') 'R7 RAM image is not the experimental kernel'
 $script:lockHash=(Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash.ToLowerInvariant()
 if($null -ne $state -and $state.stage -ne 'KnownBaseline'){Check ($state.candidate_lock_sha256 -eq $script:lockHash) 'Candidate changed since earlier phase'}
 return $m
}
function Same-SSC{
 Check ((Read-Device 'getprop ro.product.vendor.device' 'board') -ceq 'flame') 'Wrong board'
 Check ((Read-Device 'getprop sys.boot_completed' 'boot-completed') -eq '1') 'Desktop boot incomplete'
 Check ((Read-Device 'getenforce' 'selinux') -eq 'Enforcing') 'SELinux not Enforcing'
 $u=(Read-Device 'cat /proc/uptime' 'uptime') -split '\s+'
 Check ([double]::Parse($u[0],[Globalization.CultureInfo]::InvariantCulture) -ge 300) 'Wait at least five minutes of stable desktop'
 foreach($key in @('registry_ready','listener_registered','ssc_ready')){Check ((Read-Device "getprop vendor.flame.sensor.$key" "ssc-$key") -eq '1') "SSC $key not ready"}
 Check ((Read-Device 'getprop vendor.flame.sensor.suid_observed' 'suid') -ceq 'ready:r=ok,a=ok,g=ok') 'True R7 SUID gate absent'
 foreach($pair in @(@('/vendor/lib64/libflame_chre_sdsp.so','e08dcf7bae7e41f74cda44e74c82e13460092bb4c908b723bebc2bf0dbea89d9'),@('/vendor/bin/flame_sscrpcd','992ddad87cf120d8c1d163536950f88537ab9badd89986d6573071805dfac184'))){
   $row=(Read-Device ("sha256sum "+$pair[0]) 'ssc-binary-hash') -split '\s+';Check ($row[0] -ieq $pair[1]) 'Ordinary SSC provider/listener changed'
 }
 $rp=Read-Device 'for n in /sys/class/remoteproc/remoteproc*; do [ -r $n/state ] && echo $(cat $n/name):$(cat $n/state); done' 'remoteprocs'
 $lines=@($rp -split '\r?\n'|Where-Object { $_.Trim() })
 Check ($lines.Count -eq 4 -and @($lines|Where-Object {$_ -notmatch ':running$'}).Count -eq 0) 'Four running remote processors required'
 Check ($AudioOk -and $MotionOk) 'Explicitly confirm actual speaker audio and physical sensor/rotation samples in this boot with -AudioOk -MotionOk. Read-only status alone is not physical proof.'
}
function Firmware-Lock{
 foreach($line in Get-Content -LiteralPath (Join-Path $PSScriptRoot 'venus-firmware.sha256')){
   Check ($line -match '^([a-f0-9]{64})  (venus\.(?:mdt|b0[0-4]))$') 'Bad source firmware manifest';$sha=$Matches[1];$name=$Matches[2]
   $row=(Read-Device "sha256sum /vendor/firmware/$name" 'firmware-hash') -split '\s+'
   Check ($row[0] -ceq $sha) "Original signed firmware mismatch: $name"
 }
}
function Remote-Module-Lock($m){
 foreach($file in @('flame_venus_gate.ko','venus-core.ko','venus-dec.ko')){
   $row=(Read-Device ("sha256sum "+$m.remote_module_dir+'/'+$file) 'staged-module-hash') -split '\s+'
   Check ($row[0] -ieq $m.files.PSObject.Properties["modules/$file"].Value) "Staged module hash mismatch: $file"
 }
}
function No-Early-Venus{
 Check ((Read-Device "tr -d '\000' < /proc/device-tree/soc@0/video-codec@aa00000/status" 'dt-status') -ceq 'disabled') 'Candidate DT not initially disabled'
 Check ((A @('shell','test ! -e /sys/bus/platform/devices/aa00000.video-codec && test ! -d /sys/module/flame_venus_gate && test ! -d /sys/module/venus_core && test ! -d /sys/module/venus_dec && test ! -d /sys/module/venus_enc && test ! -d /sys/bus/platform/drivers/qcom-venus') 'no-early-venus' 8 -Optional).Code -eq 0) 'Venus already enumerated/registered; failed isolation'
}
function Gate-Ready{
 Check ((Read-Device "tr -d '\000' < /proc/device-tree/soc@0/video-codec@aa00000/status" 'dt-status-after') -ceq 'okay') 'Direct DT transition missing'
 Check ((Read-Device 'cat /sys/module/flame_venus_gate/parameters/enumerate' 'gate-param') -ceq 'Y') 'Explicit gate parameter not confirmed'
 $log=Read-Device 'dmesg' 'gate-dmesg' 12
 Check ($log -notmatch 'flame-venus-gate:.*GFAIL_STOP' -and [regex]::Matches($log,'flame-venus-gate:.*GREADY').Count -eq 1) 'Missing/duplicate GREADY or GFAIL_STOP: stop, no load/retry'
 $g=Read-Device 'readlink -f /sys/bus/platform/devices/aa00000.video-codec/iommu_group' 'iommu-group'
 Check ($g -match '^/sys/kernel/iommu_groups/[0-9]+$') 'Actual IOMMU group missing'
 Check ((Read-Device "cat $g/type" 'iommu-type') -ceq 'DMA') 'Not strict DMA domain'
 Check ((Read-Device "ls -1 $g/devices" 'iommu-exclusive') -ceq 'aa00000.video-codec') 'Group not exclusive'
 $rs=Read-Device "cat $g/reserved_regions" 'iommu-reserved'
 Check ($rs -match '(?im)^0x0+\s+0x0*257fffff\s+reserved\s*$' -and $rs -match '(?im)^0x0*e0000000\s+0x0*ffffffff\s+reserved\s*$') 'Expected exact reserved IOVA low/high not observed'
}
function Decoder-Ready($m){
 Gate-Ready
 Check ((Read-Device 'readlink -f /sys/bus/platform/devices/aa00000.video-codec/driver' 'venus-driver') -match '/qcom-venus$') 'Native Venus driver not bound'
 Check ((Read-Device 'cat /sys/module/venus_core/parameters/flame_sm8150_decode' 'decode-param') -ceq 'Y') 'Reviewed decode opt-in missing'
 Check ((Read-Device 'cat /sys/module/venus_core/parameters/flame_sm8150_qtbl' 'qtbl-param') -ceq [string]$m.profile) 'Wrong reviewed qtable profile; no retry'
 Check ((A @('shell','test -d /sys/module/venus_dec && test ! -d /sys/module/venus_enc') 'decoder-only' 8 -Optional).Code -eq 0) 'Decoder absent or encoder present'
 Check ((Read-Device 'cat /sys/bus/platform/devices/aa00000.video-codec/flame_status' 'hfi') -ceq ("HFI_READY_UNVERIFIED_FRAME profile="+$m.profile)) 'HFI not ready / failed quarantine / wrong profile. No video open'
 Check (-not [string]::IsNullOrEmpty($Device)) 'Specify exact decoder /dev/videoN; no auto fallback'
 $node=$Device.Substring(5)
 Check ((Read-Device "cat /sys/class/video4linux/$node/name" 'decoder-name') -ceq 'qcom-venus-decoder') 'Wrong decoder node'
 Check ((Read-Device "readlink -f /sys/class/video4linux/$node/device" 'decoder-parent') -match '/aa00000\.video-codec(?:/|$)') 'Wrong physical decoder parent'
 Check ((Read-Device 'id -u' 'required-root') -eq '0') 'Explicit approved adb root session required; no auto root'
}
$boot='unknown';$kernel='unknown';$script:lockHash=''
try{
 $boot=Read-Device 'cat /proc/sys/kernel/random/boot_id' 'boot'
 Check ($boot -match '^[a-f0-9-]{36}$') 'Invalid boot ID'
 $kernel=Read-Device 'uname -r' 'kernel'
 if($Phase -eq 'Recovery'){
   Snapshot 'recovery';Preserve-Pstore
   Write-Host 'Recovery evidence retained. Original R7/R8 RAM kit must be booted manually if required. No reset or module removal performed.'
   exit 0
 }
 Known-Kit
 if($Phase -eq 'KnownBaseline'){
   Check ($null -eq $state) 'New experiment requires a fresh RunDir'
   Check ($kernel -match 'f25-r7$') 'Known baseline must be R7/R8 shared f25-r7 RAM boot'
   Same-SSC;Snapshot 'known-baseline';Save 'KnownBaseline'
   Write-Host 'Known base checked. Manually boot only the independently reviewed new RAM kit (disabled Venus), then CandidateBaseline. No flash.'
   exit 0
 }
 $m=Candidate-Lock
 Check ($kernel -ceq $m.kernel_release) 'Wrong running experiment kernel; do not load modules'
 switch($Phase){
 'CandidateBaseline' {
   Require-Stage 'KnownBaseline'
   Check ($state.boot_id -ne $boot) 'Not a fresh experimental RAM boot'
   Same-SSC;Firmware-Lock;No-Early-Venus;Snapshot 'before-enumeration';Save 'CandidateBaseline' $lockHash
   Write-Host 'Only now, after separate explicit authorization and kernel/module review, perform the ONE reviewed direct enumeration action manually. Run Enumerated afterward. No automatic action.'
 }
 'Enumerated' {
   Require-Stage 'CandidateBaseline' -SameBoot
   Check ($ReviewedModules.IsPresent) 'Confirm gate file reviewed and loaded manually exactly once'
   Same-SSC;Firmware-Lock;Remote-Module-Lock $m;Gate-Ready
   Check ((A @('shell','test ! -L /sys/bus/platform/devices/aa00000.video-codec/driver && test ! -d /sys/module/venus_core && test ! -d /sys/module/venus_dec && test ! -d /sys/module/venus_enc') 'unbound-after-gate' 8 -Optional).Code -eq 0) 'Unexpected core/decoder/encoder binding before separate review'
   Snapshot 'enum-only';Save 'Enumerated' $lockHash
   Write-Host ("GREADY (enumeration only). After separate authorization, manually load reviewed core and decoder with exact selected qtable profile "+$m.profile+". No encoder, no CVP, no retry. Run DecoderReady afterward.")
 }
 'DecoderReady' {
   Require-Stage 'Enumerated' -SameBoot;Check ($ReviewedModules.IsPresent) 'Confirm independently reviewed core+decoder were loaded manually'
   Same-SSC;Firmware-Lock;Remote-Module-Lock $m;Decoder-Ready $m;Snapshot 'hfi-ready';Save 'DecoderReady' $lockHash
   Write-Host 'Native HFI ready, not decoded frames. Run Decode explicitly.'
 }
 'Decode' {
   Require-Stage 'DecoderReady' -SameBoot;Check ($ReviewedModules.IsPresent) 'Confirm same manually loaded reviewed modules'
   Same-SSC;Decoder-Ready $m
   $probeLog=Join-Path $RunDir 'hardware-output'
   & powershell.exe -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PSScriptRoot 'Probe-Venus.ps1') -Serial $Serial -Device $Device -Profile ([string]$m.profile) -RunReviewed -Adb $Adb -LogRoot $probeLog
   Check ($LASTEXITCODE -eq 0) 'Direct real V4L2 hardware probe failed or cleanup/health not confirmed'
   $results=@(Get-ChildItem -LiteralPath $probeLog -Filter result.json -Recurse -File|Sort-Object LastWriteTimeUtc -Descending)
   Check ($results.Count -eq 1) 'Expected exactly one hardware attempt result'
   $r=Get-Content -LiteralPath $results[0].FullName -Raw|ConvertFrom-Json
   Check ($r.status -ceq 'PASS_HW_DECODE' -and $r.boot_id -eq $boot -and $r.profile -eq [string]$m.profile -and $r.node -eq $Device) 'Hardware result not final pass/same boot'
   Same-SSC;Snapshot 'decoded';Save 'Decode' $lockHash
   Write-Host 'Direct native V4L2 H264 proof complete. Android MediaCodec is separate: manually open GCam once, test preview/photo, then run Camera with actual result.'
 }
 'Camera' {
   Require-Stage 'Decode' -SameBoot
   Check ($CameraResult -ne 'not_run') 'Provide actual manually observed preview/photo result, not assumed'
   Same-SSC;Snapshot 'camera';$CameraResult|Set-Content -LiteralPath (Join-Path $run 'camera-manual-result.txt')
   Save 'Camera' $lockHash
   Write-Host 'GCam result captured separately. GCam success does not by itself prove MediaCodec used Venus.'
 }
 }
} catch{
 $_|Out-String|Set-Content -LiteralPath (Join-Path $run 'phase-error.txt')
 try{Snapshot 'failure';Preserve-Pstore}catch{}
 Save 'FAILED' $lockHash
 Write-Error -ErrorAction Continue $_
 Write-Warning "Stop. Do not reload, switch profile, unbind, or force reset. If necessary manually RAM boot the known stable kit, then run Recovery. Local logs: $run"
 exit 1
}
Write-Host "Phase evidence: $run"
exit 0
