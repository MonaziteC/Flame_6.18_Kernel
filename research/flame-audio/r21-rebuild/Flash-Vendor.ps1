[CmdletBinding()]
param([switch]$Rollback)
$ErrorActionPreference='Stop'
Set-Location -LiteralPath $PSScriptRoot
$env:PATH=@((Join-Path $PSScriptRoot 'platform-tools'),$PSScriptRoot,$env:PATH) -join [IO.Path]::PathSeparator
$exe=(Get-Command fastboot.exe -CommandType Application).Source
$old='vendor_618_v29r5_R17-native-audio-AOD.img'
$new='vendor_Flame_R21-Rebuild.img'
if ((Get-FileHash -LiteralPath $old -Algorithm SHA256).Hash -ine 'ce0eb118e47965b20998109c671826acc980233d9cf424fc91b12a8aea00da88') {throw 'Keep an intact R17 rollback image here.'}
if ($Rollback) {$img=$old;$word='RESTORE-R17'} else {
 if ((Get-FileHash -LiteralPath $new -Algorithm SHA256).Hash -ine '3b5e56e51aa715ea3e12e3c9f70952537e763195c298cf47b7d31e369cd9e4dc') {throw 'Wrong R21 image.'}
 $img=$new;$word='FLASH-R21'
}
$devs=@(& $exe devices | Where-Object {$_ -match '\S'})
if ($LASTEXITCODE -ne 0 -or $devs.Count -ne 1 -or $devs[0] -notmatch '^([A-Za-z0-9_.:-]+)\s+fastboot\s*$'){throw 'Connect only one flame in fastbootd.'}
$serial=$Matches[1]
function Confirm-DeviceValue([string]$key,[string]$value){
 $psi=New-Object System.Diagnostics.ProcessStartInfo
 $psi.FileName=$exe
 $psi.Arguments="-s $serial getvar $key"
 $psi.UseShellExecute=$false
 $psi.RedirectStandardError=$true
 $psi.RedirectStandardOutput=$true
 $p=[Diagnostics.Process]::Start($psi)
 if (!$p.WaitForExit(12000)){$p.Kill();throw 'getvar timeout'}
 $out=$p.StandardError.ReadToEnd()+"`n"+$p.StandardOutput.ReadToEnd()
 if($p.ExitCode -ne 0 -or $out -notmatch ('(?m)^\s*(?:\(bootloader\)\s*)?'+[regex]::Escape($key)+':\s*'+[regex]::Escape($value)+'\s*$')){throw "STOP: $key must be $value. $out"}
}
function Confirm-Flame {
 Confirm-DeviceValue product flame
 Confirm-DeviceValue current-slot b
 Confirm-DeviceValue is-userspace yes
 Confirm-DeviceValue 'is-logical:vendor_b' yes
}
Confirm-Flame
Write-Host "This will overwrite vendor_b on $serial with $img. Use only with the matching unlocked test system."
if ((Read-Host "Type $word to proceed") -cne $word){throw 'Cancelled'}
Confirm-Flame
& $exe -s $serial flash vendor_b $img
if($LASTEXITCODE -ne 0){throw 'Flash failed. Stay in fastbootd and check the output.'}
Write-Host 'Vendor written. Returning to bootloader.'
& $exe -s $serial reboot bootloader
if($LASTEXITCODE -ne 0){throw 'Return to bootloader manually.'}
