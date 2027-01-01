#requires -Version 5.1
# Temporary keep-awake wrapper for the exact reviewed R14 entry. Never a hardware-gate bypass.
[CmdletBinding()]
param([Parameter(Mandatory=$true)][ValidatePattern('^[A-Za-z0-9][A-Za-z0-9_.:-]*$')][string]$Serial,
      [Parameter(Mandatory=$true)][switch]$Reviewed,[switch]$Airbrush,[switch]$NativeDecoder,[switch]$NativeEncoder,[switch]$PublicDecoder)
$ErrorActionPreference='Stop';Set-StrictMode -Version Latest
$root=$PSScriptRoot;$logRoot=Join-Path $root 'VenusLogs'
$run=Join-Path $logRoot ('R16-ForceAwake-'+(Get-Date -Format 'yyyyMMdd-HHmmss')+'-'+[guid]::NewGuid().ToString('N').Substring(0,6))
[void](New-Item -ItemType Directory -Force -Path $logRoot);[void](New-Item -ItemType Directory -Path $run)
$runner=Join-Path $root 'Test-R16-Joint.ps1';$adb=Join-Path (Split-Path -Parent $root) 'adb.exe'
$release='6.18.39-4k-g3dd93d5f1d92-dirty-f25-r16-late-joint';$boot='';$slot='';$deviceSerial='';$uid='';$pins=@();$runLock=$null;$changedTimeout=$false;$changedStay=$false;$timeoutOriginal='';$stayOriginal='';$restoreErrors=@();$exitCode=1;$childStarted=$false;$childExit=-1;$reason='not started';$seq=0
function Need([bool]$ok,[string]$why){if(!$ok){throw $why}}
function Log([string]$txt){Write-Host $txt;Add-Content -LiteralPath (Join-Path $run 'steps.txt') -Encoding UTF8 -Value ("$(Get-Date -Format o) $txt")}
function Quote-Arg([string]$value){
 Need ($value -cnotmatch '[\x00-\x1f"]') 'Unsafe adb argument'
 if($value -match '\s' -or !$value){return '"'+($value -replace '(\\+)$','$1$1')+'"'};return $value
}
function Adb([string[]]$Arguments,[int]$Seconds=10){
 $script:seq++
 $psi=[Diagnostics.ProcessStartInfo]::new();$psi.FileName=$adb;$psi.Arguments=((@('-s',$Serial)+$Arguments|ForEach-Object{Quote-Arg $_}) -join ' ')
 $psi.UseShellExecute=$false;$psi.CreateNoWindow=$true;$psi.RedirectStandardOutput=$true;$psi.RedirectStandardError=$true
 $p=[Diagnostics.Process]::new();$p.StartInfo=$psi
 try{
  Need ($p.Start()) 'Could not start adb'
  $o=$p.StandardOutput.ReadToEndAsync();$e=$p.StandardError.ReadToEndAsync()
  if(!$p.WaitForExit($Seconds*1000)){try{$p.Kill()}catch{};throw "adb timed out: $($Arguments[0]); outcome unknown"}
  if(!$o.Wait(3000) -or !$e.Wait(3000)){throw 'adb output drain incomplete'}
  $rc=$p.ExitCode;$out=$o.Result.Trim();$err=$e.Result.Trim()
  if($rc -ne 0){throw "adb $($Arguments[0]) failed rc=$rc ($err)"}
  return $out
 }finally{$p.Dispose()}
}
function Pin([string]$File,[string]$Sha){
 $f=[IO.File]::Open($File,[IO.FileMode]::Open,[IO.FileAccess]::Read,[IO.FileShare]::Read)
 try{$h=[Security.Cryptography.SHA256]::Create();try{$actual=([BitConverter]::ToString($h.ComputeHash($f))).Replace('-','').ToLowerInvariant()}finally{$h.Dispose()};Need ($actual -ceq $Sha) "Wrong reviewed file: $File";return $f}catch{$f.Dispose();throw}
}
function Read-Boot {return (Adb @('shell','cat','/proc/sys/kernel/random/boot_id'))}
function Read-AndroidUser { $n=Adb @('shell','am','get-current-user');Need ($n -cmatch '^[0-9]{1,7}$') 'Cannot identify current Android user';return $n }
function Read-DeviceSerial {
 $s=Adb @('shell','getprop','ro.serialno');if(!$s){$s=Adb @('get-serialno')};Need ($s -cmatch '^[A-Za-z0-9._:-]{1,128}$' -and $s -cnotmatch '^(?:unknown|offline|device|null)$') 'Cannot identify this Android device';return $s
}
function Same-Device([bool]$ExactBoot){
 Need ((Adb @('get-state')) -ceq 'device') 'ADB is not ready'
 Need ((Adb @('shell','id','-u')) -ceq '0') 'Existing authorized adb root required; wrapper never restarts adbd'
 Need ((Adb @('shell','getprop','ro.product.vendor.device')) -ceq 'flame' -and (Adb @('shell','getprop','ro.hardware')) -ceq 'sm8150') 'Wrong board/init hardware'
 Need ((Adb @('shell','uname','-r')) -ceq $release) 'Wrong running R16 kernel'
 Need ((Adb @('shell','getenforce')) -ceq 'Enforcing') 'SELinux must remain Enforcing'
 Need ((Adb @('shell','getprop','ro.boot.slot_suffix')) -ceq $slot) 'Android slot changed'
 Need ((Read-DeviceSerial) -ceq $deviceSerial) 'Android device identity changed'
 Need ((Read-AndroidUser) -ceq $uid) 'Android user changed; do not modify another user'
 if($ExactBoot){Need ((Read-Boot) -ceq $boot) 'Boot changed';Need ((Adb @('shell','getprop','sys.boot_completed')) -ceq '1') 'Android desktop not ready'}
}
function No-Attempt {
 $marker=Join-Path $logRoot ("boot-"+$boot+".gate-attempted")
 Need (!(Test-Path -LiteralPath $marker)) 'Existing gate attempt for this boot. Do not delete markers; start a fresh reviewed RAM boot.'
 $remote="/data/local/tmp/flame-venus-r16-$boot"
 # Includes dangling symlinks, old versions and partially failed attempts.
 [void](Adb @('shell',"test ! -e $remote && test ! -L $remote && test ! -d /sys/module/flame_venus_gate && test ! -d /sys/module/venus_core && test ! -d /sys/module/venus_dec && test ! -d /sys/module/venus_enc && test ! -e /sys/bus/platform/devices/aa00000.video-codec && test ! -d /sys/bus/platform/drivers/qcom-venus"))
}
function Read-Setting([string]$Scope,[string]$Key){
 $words=if($Scope -ceq 'system'){@('shell','settings','--user',$uid,'get','system',$Key)}else{@('shell','settings','get','global',$Key)}
 $v=Adb $words
 Need ($v -ceq 'null' -or $v -cmatch '^-?[0-9]{1,10}$') "Unexpected original setting $Scope/$Key; no mutation"
 return $v
}
function Write-Setting([string]$Scope,[string]$Key,[string]$Value){
 $verb=if($Value -ceq 'null'){'delete'}else{'put'}
 $words=if($Scope -ceq 'system'){@('shell','settings','--user',$uid,$verb,'system',$Key)}else{@('shell','settings',$verb,'global',$Key)}
 if($verb -ceq 'put'){$words+=@($Value)}
 [void](Adb $words)
 Need ((Read-Setting $Scope $Key) -ceq $Value) "Setting write not verified: $Scope/$Key"
}
function Is-AwakeUnlocked {
 $p=Adb @('shell','dumpsys -t 4 power | grep -E ''^[[:space:]]*mWakefulness(Raw|Changing)?='' | head -n 12')
 $w=Adb @('shell','dumpsys -t 4 window policy | grep -E ''^[[:space:]]*(inputRestricted|deviceHasKeyguard|showing)=(true|false)$'' | head -n 16')
 $a=@([regex]::Matches($p,'(?m)^\s*mWakefulness(?:Raw)?=(Awake|Asleep|Dozing|Dreaming)\s*$')|ForEach-Object{$_.Groups[1].Value}|Sort-Object -Unique)
 $c=@([regex]::Matches($p,'(?m)^\s*mWakefulnessChanging=(true|false)\s*$')|ForEach-Object{$_.Groups[1].Value}|Sort-Object -Unique)
 $k=@([regex]::Matches($w,'(?m)^\s*inputRestricted=(true|false)\s*$')|ForEach-Object{$_.Groups[1].Value}|Sort-Object -Unique)
 return ($a.Count -eq 1 -and $a[0] -ceq 'Awake' -and $c.Count -eq 1 -and $c[0] -ceq 'false' -and $k.Count -eq 1 -and $k[0] -ceq 'false')
}
function Restore-Setting([string]$Scope,[string]$Key,[string]$Original,[string]$Temporary){
 # Restore persistent settings even after a reboot of this same exact device,
 # slot, kernel, and active user; never touch another OS or user.
 Same-Device $false
 $now=Read-Setting $Scope $Key
 if($now -ceq $Original){Log "Already restored: $Scope/$Key=$Original";return}
 Need ($now -ceq $Temporary) "Setting was changed externally: $Scope/$Key=$now; not overwriting it"
 Write-Setting $Scope $Key $Original
 Log "Restored: $Scope/$Key=$Original"
}
try{
 Need $Reviewed 'Explicit -Reviewed required'
 Need (Test-Path -LiteralPath $adb -PathType Leaf) 'Place Flame-R16 in the original platform-tools folder'
 $psExe=(Get-Command 'powershell.exe' -CommandType Application -ErrorAction Stop).Source
 $pins+=@(Pin $runner 'FINAL_PARENT_RUNNER_SHA')
 $pins+=@(Pin (Join-Path $root 'candidate-lock.json') 'FINAL_CANDIDATE_SHA')
 $pins+=@(Pin (Join-Path $root 'Common.ps1') 'FINAL_COMMON_SHA')
 # Serialize force wrappers in this folder. This file is not the hardware marker.
 $runLock=[IO.File]::Open((Join-Path $logRoot 'R16-force-awake-host.lock'),[IO.FileMode]::OpenOrCreate,[IO.FileAccess]::ReadWrite,[IO.FileShare]::None)
 $boot=Read-Boot;Need ($boot -cmatch '^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$') 'Invalid boot ID'
 $slot=Adb @('shell','getprop','ro.boot.slot_suffix');Need (@('_b','b') -ccontains $slot) 'Expected reviewed B slot'
 $uid=Read-AndroidUser;$deviceSerial=Read-DeviceSerial
 Same-Device $true;No-Attempt
 $notes=Adb @('shell','sha256sum','/sys/kernel/notes');Need ($notes -cmatch '^0e1480586e0aa33ab4d4fec463172415d7435db7dc71b24378adf62f1ef9f645\s+/sys/kernel/notes$') 'Wrong exact kernel notes'
 $timeoutOriginal=Read-Setting 'system' 'screen_off_timeout';$stayOriginal=Read-Setting 'global' 'stay_on_while_plugged_in'
 # Durable receipt BEFORE the first possibly persistent change. Null = absent/delete.
 [ordered]@{boot_id=$boot;slot=$slot;device_serial=$deviceSerial;android_user=$uid;screen_off_timeout=$timeoutOriginal;stay_on_while_plugged_in=$stayOriginal;note='If wrapper is interrupted before finally, restore these exact values; null means delete.'}|ConvertTo-Json|Set-Content -LiteralPath (Join-Path $run 'settings-original.json') -Encoding UTF8
 Log 'Temporarily hold the display awake; do not lock it. This does not bypass secure lock, suspend, SSC or the Venus gate.'
 # Mark change before calling adb: a lost connection can conceal a successful write.
 if($timeoutOriginal -cne '1800000'){$changedTimeout=$true;Write-Setting 'system' 'screen_off_timeout' '1800000'}
 if($stayOriginal -cne '7'){$changedStay=$true;Write-Setting 'global' 'stay_on_while_plugged_in' '7'}
 Log 'Unlock the phone manually now; close camera/video apps and leave the display on. Waiting for actual unlocked state (up to 90 seconds).'
 $clock=[Diagnostics.Stopwatch]::StartNew();$unlocked=$false
 while($clock.Elapsed.TotalSeconds -lt 90){if(Is-AwakeUnlocked){$unlocked=$true;break};Start-Sleep -Seconds 2}
 Need $unlocked 'Phone not actually awake and unlocked; stop before hardware'
 Same-Device $true;No-Attempt
 Need ((Read-Setting 'system' 'screen_off_timeout') -ceq '1800000' -and (Read-Setting 'global' 'stay_on_while_plugged_in') -ceq '7') 'Temporary settings changed; stop before hardware'
 Need (Is-AwakeUnlocked) 'Phone became locked; stop before hardware'
 Log 'Starting actual 420-second R16 stability window; only explicitly selected hardware stages may follow.'
 $childStarted=$true
 $argsForChild=@('-NoProfile','-ExecutionPolicy','Bypass','-File',$runner,'-Serial',$Serial,'-Reviewed','-ExpectedBoot',$boot);if($Airbrush){$argsForChild+=@('-Airbrush')};if($NativeDecoder){$argsForChild+=@('-NativeDecoder')};if($NativeEncoder){$argsForChild+=@('-NativeEncoder')};if($PublicDecoder){$argsForChild+=@('-PublicDecoder')}; & $psExe @argsForChild
 $childExit=[int]$LASTEXITCODE;Need ($childExit -eq 0) "Reviewed child stopped, exit=$childExit. Inspect its own evidence ZIP; no retry."
 $exitCode=0;$reason='Reviewed child completed; inspect exact selected-stage evidence'
}catch{$reason=$_.Exception.Message;Log ('STOP: '+$reason)}finally{
 if($changedStay){try{Restore-Setting 'global' 'stay_on_while_plugged_in' $stayOriginal '7'}catch{$restoreErrors+=@("global/stay_on_while_plugged_in: $($_.Exception.Message)")}}
 if($changedTimeout){try{Restore-Setting 'system' 'screen_off_timeout' $timeoutOriginal '1800000'}catch{$restoreErrors+=@("system/screen_off_timeout: $($_.Exception.Message)")}}
 if($restoreErrors.Count){$exitCode=1;foreach($msg in $restoreErrors){Write-Warning ('RESTORE REQUIRED: '+$msg)};Write-Warning "Original exact values saved at $run/settings-original.json. Restore manually after reconnect; null means delete. Do not remove hardware markers."}
 if($null -ne $runLock){$runLock.Dispose()};foreach($f in $pins){$f.Dispose()}
 [ordered]@{status=if($exitCode -eq 0){'CHILD_COMPLETED'}else{'STOP'};reason=$reason;boot_id=$boot;child_started=$childStarted;child_exit=$childExit;restoration=if($restoreErrors.Count){'REQUIRED'}else{'NONE_OR_VERIFIED'};restore_errors=$restoreErrors}|ConvertTo-Json|Set-Content -LiteralPath (Join-Path $run 'wrapper-summary.json') -Encoding UTF8
 Write-Host "Wrapper settings evidence: $run"
}
exit $exitCode
