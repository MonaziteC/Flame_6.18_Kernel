#requires -Version 5.1
# Optional camera probe lifecycle only. No camera launch, grants, replacement, or automatic removal.
[CmdletBinding()]
param(
 [Parameter(Mandatory=$true)][ValidatePattern('^[A-Za-z0-9][A-Za-z0-9_.:-]*$')][string]$Serial,
 [ValidateSet('Status','Install','Remove')][string]$Mode='Status'
)
$ErrorActionPreference='Stop'
$pkg='org.flame.yuvprobe.r13'
$expected='8ad9f359a223b4746efd89861bb8e80279f3e2e832579dc6d63195fb0b7e329b'
$root=Split-Path -Parent $PSScriptRoot
$adb=Join-Path (Split-Path -Parent $root) 'adb.exe'
$apk=Join-Path $PSScriptRoot 'FlameYuvProof.apk'
if (!(Test-Path -LiteralPath $adb -PathType Leaf)) {throw 'Use platform-tools/Flame-R13/Camera.'}
function Run([string[]]$A) {
 # Only fixed remote commands, validated serial, or filesystem paths. No shell interpolation.
 $psi=New-Object Diagnostics.ProcessStartInfo
 $psi.FileName=$adb;$psi.UseShellExecute=$false;$psi.CreateNoWindow=$true
 $psi.RedirectStandardOutput=$true;$psi.RedirectStandardError=$true
 foreach($arg in $A){if($arg -match '["\r\n\x00]' -or $arg.EndsWith('\')){throw 'Invalid ADB argument.'}}
 $psi.Arguments=($A | ForEach-Object {'"'+$_+'"'}) -join ' '
 $proc=New-Object Diagnostics.Process;$proc.StartInfo=$psi
 try {
  if(!$proc.Start()){throw 'ADB did not start.'}
  $stdout=$proc.StandardOutput.ReadToEndAsync();$stderr=$proc.StandardError.ReadToEndAsync()
  if(!$proc.WaitForExit(30000)){try{$proc.Kill()}catch{};throw 'ADB timed out, outcome unknown; no retry.'}
  if(!([Threading.Tasks.Task]::WaitAll([Threading.Tasks.Task[]]@($stdout,$stderr),3000))){throw 'ADB pipes incomplete; no retry.'}
  if($proc.ExitCode -ne 0){throw ('ADB failed (rc='+$proc.ExitCode+'); no retry.')}
  return $stdout.Result.Trim()
 }finally{$proc.Dispose()}
}
function Identity {
 $table=Run -A @('devices');$all=@($table -split '\r?\n' | Where-Object{ $_.Trim() -and $_ -cnotmatch '^List of devices attached\s*$'})
 if($all.Count -ne 1 -or $all[0] -cnotmatch '^([^\s]+)\s+device\s*$' -or $Matches[1] -cne $Serial){throw 'Expected one authorized requested device; no action.'}
 if((Run -A @('-s',$Serial,'shell','getprop ro.product.vendor.device')) -cne 'flame' -or (Run -A @('-s',$Serial,'shell','uname -r')) -cne '6.18.39-4k-g3dd93d5f1d92-dirty-f25-r13-joint'){throw 'Not the matching Flame R13 kernel.'}
 if((Run -A @('-s',$Serial,'shell','am get-current-user')) -cne '0'){throw 'R13 manual diagnostic is for active Android owner user 0 only.'}
 if((Run -A @('-s',$Serial,'shell','getprop sys.boot_completed')) -cne '1'){throw 'Android has not finished booting.'}
}
function Installed {
 # -u would report per-user uninstalled packages; we do not query or touch those.
 $list=Run -A @('-s',$Serial,'shell',"pm list packages --user 0 $pkg")
 $rows=@($list -split '\r?\n'|Where-Object{$_ -ceq ('package:'+$pkg)})
 if($rows.Count -eq 0){return $false}
 if($rows.Count -ne 1){throw 'Ambiguous installed R13 package.'}
 $p=Run -A @('-s',$Serial,'shell',"pm path --user 0 $pkg")
 if($p -cnotmatch '^package:(/data/app/[A-Za-z0-9_./~=-]+/base\.apk)$'){throw 'Unexpected installed APK layout.'}
 $path=$Matches[1];$line=Run -A @('-s',$Serial,'shell',"sha256sum $path")
 $f=@($line -split '\s+')
 if($f.Count -ne 2 -or $f[0] -cne $expected -or $f[1] -cne $path){throw 'Installed package is not this reviewed diagnostic. No overwrite/removal.'}
 return $true
}
Identity
$already=Installed
if($Mode -ceq 'Status'){Write-Output ("Verified R13 diagnostic installed: "+$already);return}
if($Mode -ceq 'Install'){
 if($already){Write-Output 'Exact R13 diagnostic already installed; no change.';return}
 $stream=[IO.File]::Open($apk,[IO.FileMode]::Open,[IO.FileAccess]::Read,[IO.FileShare]::Read)
 try {
  $hasher=[Security.Cryptography.SHA256]::Create()
  try{$digest=([BitConverter]::ToString($hasher.ComputeHash($stream))).Replace('-','').ToLowerInvariant()}finally{$hasher.Dispose()}
  if($digest -cne $expected){throw 'Local R13 APK SHA mismatch.'}
  Identity
  if(Installed){throw 'State changed; no additional install.'}
  $r=Run -A @('-s',$Serial,'install','-R','--user','0',$apk)
  if($r -notmatch '(?m)^Success\s*$' -or !(Installed)){throw 'Install unconfirmed; do not retry automatically.'}
  Write-Output 'R13 diagnostic installed for owner. Open it manually and grant Camera only if desired.'
 } finally {$stream.Dispose()};return
}
if(!$already){Write-Output 'R13 diagnostic absent; no change.';return}
if((Read-Host 'Type REMOVE-R13-YUV to remove only this verified diagnostic for Android owner user 0') -cne 'REMOVE-R13-YUV'){throw 'Cancelled.'}
Identity
if(!(Installed)){throw 'Package state changed; no removal.'}
$r=Run -A @('-s',$Serial,'shell',"pm uninstall --user 0 $pkg")
if($r -cne 'Success' -or (Installed)){throw 'Removal unconfirmed.'}
Write-Output 'Only the selected R13 diagnostic was removed for owner user 0.'
