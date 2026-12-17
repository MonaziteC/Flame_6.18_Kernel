# Requires Windows PowerShell 5.1+ and Android platform-tools.
[CmdletBinding()]
param([switch]$Boot)
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$fastboot = (Get-Command fastboot.exe -CommandType Application).Source
function Read-Fastboot([string]$Arguments, [int]$Seconds = 8) {
    $start = New-Object System.Diagnostics.ProcessStartInfo
    $start.FileName = $fastboot
    $start.Arguments = $Arguments
    $start.UseShellExecute = $false
    $start.RedirectStandardError = $true
    $start.RedirectStandardOutput = $true
    $proc = [System.Diagnostics.Process]::Start($start)
    $stdout = $proc.StandardOutput.ReadToEndAsync()
    $stderr = $proc.StandardError.ReadToEndAsync()
    if (-not $proc.WaitForExit(1000*$Seconds)) {
        $proc.Kill()
        throw "Timeout during $Arguments. Check the USB driver and device."
    }
    $out = $stdout.Result + $stderr.Result
    if ($proc.ExitCode -ne 0 -or $out -match 'FAILED') { throw $out }
    return $out
}
function Get-OnlyDevice {
    $devices = @( (Read-Fastboot 'devices') -split '\r?\n' | Where-Object { $_ -match '^\S+\s+fastboot\s*$' } )
    if ($devices.Count -ne 1) { throw 'Connect exactly one Pixel 4 in bootloader fastboot.' }
    $id = ($devices[0] -split '\s+')[0]
    if ($id -notmatch '^[A-Za-z0-9_.:-]+$') { throw 'Unexpected USB serial format.' }
    return $id
}
foreach ($name in @('1-loader.img','2-ram.img')) {
    $pattern = '^([0-9a-fA-F]{64})  ' + [regex]::Escape($name) + '$'
    $line = @(Get-Content SHA256SUMS | Where-Object { $_ -match $pattern })
    if ($line.Count -ne 1 -or $line[0] -notmatch $pattern) { throw "Missing checksum for $name" }
    $expected = $Matches[1]
    if ((Get-FileHash -Algorithm SHA256 $name).Hash -ne $expected) { throw "Bad checksum for $name" }
}
$id = Get-OnlyDevice
if ((Read-Fastboot "-s $id getvar product") -notmatch '(?m)product:\s*flame\s*$') { throw 'Only flame is supported.' }
if ((Read-Fastboot "-s $id getvar unlocked") -notmatch '(?m)unlocked:\s*yes\s*$') { throw 'Bootloader is locked or state is unknown. Stop.' }
if ((Read-Fastboot "-s $id getvar version-bootloader") -match 'U-Boot') { throw 'Start at original Android bootloader.' }
Write-Host 'Image and device checks passed.'
if (-not $Boot) { Write-Host 'Check only. No image sent.'; return }
$ports = @([System.IO.Ports.SerialPort]::GetPortNames())
Read-Fastboot "-s $id boot 1-loader.img" 45
Start-Sleep -Seconds 4
$ready = $false
for ($i=0; $i -lt 40; $i++) {
    Start-Sleep -Seconds 1
    if ((Read-Fastboot 'devices') -notmatch '\sfastboot') { continue }
    $loader = Get-OnlyDevice
    if ((Read-Fastboot "-s $loader getvar version-bootloader") -match 'version-bootloader:\s*U-Boot') {
        $ready=$true
        break
    }
}
if (-not $ready) { throw 'U-Boot not detected. Second image withheld. Check Windows USB drivers.' }
Read-Fastboot "-s $loader boot 2-ram.img" 45
$limit = (Get-Date).AddSeconds(145)
$found = $false
while ((Get-Date) -lt $limit) {
    Start-Sleep -Milliseconds 500
    $new = @(Get-CimInstance Win32_SerialPort | Where-Object {
        $_.PNPDeviceID -match 'VID_1D6B&PID_0104' -and $_.DeviceID -notin $ports
    })
    if ($new.Count -ne 1) { continue }
    $serial = New-Object System.IO.Ports.SerialPort($new[0].DeviceID,115200)
    $serial.ReadTimeout = 3000
    $serial.DtrEnable = $true
    try {
        $serial.Open()
        while ((Get-Date) -lt $limit) {
            $msg = $serial.ReadLine().Trim()
            if ($msg -match '^FLAME RAM kernel=') {
                $found = $true
                Write-Host $msg
                Add-Content -Encoding ASCII -Path probe.log -Value $msg
            }
        }
    } catch { if ($found) { break } } finally { $serial.Dispose() }
}
if (-not $found) { throw 'No diagnostic line received. Do not flash. Return to Android bootloader.' }
Write-Host 'Serial capture ended. Confirm that Android starts normally.'
