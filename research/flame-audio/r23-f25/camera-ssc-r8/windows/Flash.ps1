[CmdletBinding()]
param([switch]$BuildOnly, [switch]$Rollback, [string]$OldVendor, [string]$Serial)

$ErrorActionPreference = 'Stop'
$Here = $PSScriptRoot
if ([string]::IsNullOrWhiteSpace($Here)) {
    $scriptPath = $MyInvocation.MyCommand.Path
    if ([string]::IsNullOrWhiteSpace($scriptPath)) { throw 'Run this saved script using powershell -File.' }
    $Here = [IO.Path]::GetDirectoryName([IO.Path]::GetFullPath($scriptPath))
}
if ([string]::IsNullOrWhiteSpace($OldVendor)) {
    $OldVendor = Join-Path $Here '..\Flame-R7\vendor_Flame_R23-F25-Camera-SSC-R7.img'
}
$srcHash = 'be1d41f0f6f2a670fd80a9003e4611934d1d8ce1ed8ea72dd0ae9f6dc9669b53'
$dstHash = '22a7835cc9990e2847331b698c2ddf7f8ee7c6a85288d9fe32d178a12fceac24'
[long]$size = 941215744
$exe = Join-Path $Here 'fastboot.exe'
if (!$BuildOnly -and !(Test-Path -LiteralPath $exe -PathType Leaf)) { $exe = (Get-Command fastboot.exe -CommandType Application).Source }

function Verify-Exact([string]$Path, [string]$Hash) {
    if (!(Test-Path -LiteralPath $Path -PathType Leaf)) { throw "Required file missing: $Path" }
    if ((Get-Item -LiteralPath $Path).Length -ne $size -or (Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash -ine $Hash) {
        throw "Wrong vendor image: $Path"
    }
}

# Read-only fastboot queries; isolate inherited Android serial for these calls.
function Read-Fastboot([string]$Arguments) {
    $psi = New-Object System.Diagnostics.ProcessStartInfo
    $psi.FileName = $exe
    $psi.Arguments = $Arguments
    $psi.UseShellExecute = $false
    $psi.CreateNoWindow = $true
    $psi.RedirectStandardError = $true
    $psi.RedirectStandardOutput = $true
    [void]$psi.EnvironmentVariables.Remove('ANDROID_SERIAL')
    $p = [Diagnostics.Process]::Start($psi)
    try {
        $outTask = $p.StandardOutput.ReadToEndAsync()
        $errTask = $p.StandardError.ReadToEndAsync()
        if (!$p.WaitForExit(12000)) {
            $p.Kill()
            throw "Fastboot read-only query timed out: $Arguments"
        }
        [pscustomobject]@{
            Code = $p.ExitCode
            Output = $outTask.Result
            Error = $errTask.Result
        }
    } finally { $p.Dispose() }
}

function Get-OneSerial {
    $r = Read-Fastboot 'devices'
    if ($r.Code -ne 0) { throw "Cannot query fastboot devices: $($r.Error)" }
    $lines = @($r.Output -split '\r?\n' | Where-Object { $_ -match '\S' })
    if ($lines.Count -ne 1 -or $lines[0] -notmatch '^([A-Za-z0-9_.:-]+)\s+fastboot\s*$') {
        throw 'Connect exactly one Pixel 4 in fastbootd.'
    }
    return [string]$Matches[1]
}

function Confirm-DeviceValue([string]$Device, [string]$Key, [string]$Value) {
    $r = Read-Fastboot "-s $Device getvar $Key"
    $all = $r.Error + "`n" + $r.Output
    $pattern = '(?m)^\s*(?:\(bootloader\)\s*)?' + [regex]::Escape($Key) + ':\s*' + [regex]::Escape($Value) + '\s*$'
    if ($r.Code -ne 0 -or $all -notmatch $pattern) { throw "STOP: $Key must be $Value. $all" }
}
function Confirm-Flame([string]$Device) {
    if ((Get-OneSerial) -cne $Device) { throw 'Device changed; no flash performed.' }
    Confirm-DeviceValue $Device 'product' 'flame'
    Confirm-DeviceValue $Device 'unlocked' 'yes'
    $slot = Read-Fastboot "-s $Device getvar current-slot"
    if ($slot.Code -ne 0 -or ($slot.Output + "`n" + $slot.Error) -notmatch '(?m)^\s*(?:\(bootloader\)\s*)?current-slot:\s*[ab]\s*$') { throw 'Cannot verify A/B recovery slot; no flash.' }
    # Recovery can be on A or B; the explicit write target is vendor_b only.
    Confirm-DeviceValue $Device 'is-userspace' 'yes'
    Confirm-DeviceValue $Device 'is-logical:vendor_b' 'yes'
    $part = Read-Fastboot "-s $Device getvar partition-size:vendor_b"
    $line = $part.Error + "`n" + $part.Output
    if ($part.Code -ne 0 -or $line -notmatch '(?im)^\s*(?:\(bootloader\)\s*)?partition-size:vendor_b:\s*(0x[0-9a-f]+|[0-9]+)\s*$') { throw 'Cannot verify vendor_b size' }
    if ([long]$Matches[1] -ne $size) { throw 'Unexpected vendor_b size. Stop.' }
}

if (!(Test-Path -LiteralPath $OldVendor -PathType Leaf)) {
 $OldVendor=(Read-Host 'Drag the ORIGINAL R7 vendor .img here and press Enter').Trim().Trim('"').Trim("'")
}
Verify-Exact $OldVendor $srcHash
if (!$Rollback) {
 $dest=Join-Path $Here 'vendor_Flame_R23-F25-Camera-SSC-R8.img'
 if (!(Test-Path -LiteralPath $dest)) {
  $temp=Join-Path $Here ([guid]::NewGuid().ToString('N')+'.tmp')
  try {
   [IO.File]::Copy($OldVendor,$temp,$false)
   $stream=[IO.File]::Open($temp,'Open','ReadWrite','None')
   try {
    $deltaPath=Join-Path $Here 'delta.bin'
    if((Get-FileHash -LiteralPath $deltaPath -Algorithm SHA256).Hash -ine '93b88e40d1b621006f9f42d0627ecb164b40b11a7faa717d878ba605fe756695'){throw 'Wrong R8 delta SHA256'}
    $blocks=[IO.File]::ReadAllBytes($deltaPath)
    if($blocks.Length -ne 20500){throw 'Wrong R8 delta length'}
    [long]$lastOffset=-1
    if(($blocks.Length % 4100) -ne 0){throw 'Bad block layout'}
    for($i=0;$i -lt $blocks.Length;$i+=4100){
     $offset=[BitConverter]::ToUInt32($blocks,$i)
     if(($offset % 4096) -ne 0 -or ([long]$offset+4096) -gt $size){throw 'Block out of range'}
     if([long]$offset -le $lastOffset){throw 'Duplicate or unsorted delta block'}
     $lastOffset=[long]$offset
     $stream.Position=$offset
     $stream.Write($blocks,($i+4),4096)
    }
    $stream.Flush()
   }finally{$stream.Dispose()}
   Verify-Exact $temp $dstHash
   [IO.File]::Move($temp,$dest)
  }finally{if(Test-Path -LiteralPath $temp){Remove-Item -LiteralPath $temp -Force}}
 }
 Verify-Exact $dest $dstHash
 Write-Host 'R8 verified.'
 if($BuildOnly){return}
}

if ($Rollback) {
    $old = (Resolve-Path -LiteralPath $OldVendor).Path
    $img = $old
    $word = 'RESTORE-R7'
    $hash = $srcHash
} else {
    $img = Join-Path $Here 'vendor_Flame_R23-F25-Camera-SSC-R8.img'
    $word = 'FLASH-F25-CAMSSC-R8'
    foreach ($entry in @{'1-loader.img'='0d59ef26bbf70e63d68a53dd1d30cab0590c1a7315c6183d2a0a216bb731badc';'2-ram.img'='4bdd74448adb1ab9a36cabdadeaf0f81efa1ce8c84d71b1c598c11f25cdeb5c8'}.GetEnumerator()) {
        $p = Join-Path (Join-Path $Here '..\Flame-R7\kit') $entry.Key
        if (!(Test-Path -LiteralPath $p -PathType Leaf) -or (Get-FileHash -LiteralPath $p -Algorithm SHA256).Hash -ine $entry.Value) { throw "Missing or wrong F25 Camera-SSC kit: $p. No flash." }
    }
    $hash = $dstHash
}
Verify-Exact $img $hash
$connected = Get-OneSerial
if (![string]::IsNullOrWhiteSpace($Serial) -and $Serial -cne $connected) {
    throw 'The requested -Serial does not match the one connected device.'
}
Confirm-Flame $connected
Write-Host "This will overwrite ONLY vendor_b on $connected with $img"
Write-Host "SHA-256: $hash"
Write-Host 'Keep the exact R7 vendor and original R7 RAM kit for rollback. No slot changes; no boot or persist flash.'
if ((Read-Host "Type $word to proceed") -cne $word) { throw 'Cancelled; no flash performed.' }

# Re-check both the device and all image hashes after the confirmation prompt.
Confirm-Flame $connected
Verify-Exact $img $hash

# Hold a read lock so no other process can replace/modify the selected image while fastboot reads it.
$guard = [IO.File]::Open($img, 'Open', 'Read', 'Read')
try {
    Verify-Exact $img $hash
    & $exe -s $connected flash vendor_b $img
    if ($LASTEXITCODE -ne 0) { throw 'Flash failed. Remain in fastbootd and inspect the output.' }
} finally { $guard.Dispose() }
Write-Host 'Vendor written successfully. Returning to original bootloader. Set active slot b in original bootloader before temporary RAM boot. Use matching R7 RAM kit.'
& $exe -s $connected reboot bootloader
if ($LASTEXITCODE -ne 0) { throw 'Return to the original bootloader manually.' }
