# Requires Windows PowerShell 5.1+ and Android platform-tools.
[CmdletBinding()]
param([switch]$Boot)
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$fastboot = Join-Path $PSScriptRoot 'fastboot.exe'
if (-not (Test-Path -LiteralPath $fastboot)) {
    $fastboot = (Get-Command fastboot.exe -CommandType Application).Source
}
function Save-UsbState([string]$Phase) {
    $rows = @("$(Get-Date -Format o) $Phase")
    try {
        $devs = @(Get-CimInstance Win32_PnPEntity -Filter "Present = TRUE" -OperationTimeoutSec 4 |
          Where-Object { $_.PNPDeviceID -like 'USB\*' -and ($_.PNPDeviceID -match 'VID_(18D1|0000|1D6B|0525)' -or $_.ConfigManagerErrorCode -ne 0 -or $_.Name -match 'Fastboot|U-Boot|Android') })
        foreach ($dev in $devs) {
            $hw = ($dev.PNPDeviceID -split '\\')[1]
            $rows += "$hw status=$($dev.Status) code=$($dev.ConfigManagerErrorCode) service=$($dev.Service)"
        }
        if ($devs.Count -eq 0) { $rows += 'No matching USB device visible.' }
    } catch { $rows += 'USB device query unavailable.' }
    $rows | Add-Content -Path usb.log -Encoding UTF8
    $rows | ForEach-Object { Write-Host $_ }
}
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
$slotInfo = Read-Fastboot "-s $id getvar current-slot"
if ($slotInfo -notmatch '(?m)current-slot:\s*([ab])\s*[System.IO.Ports.SerialPort]::GetPortNames())
Save-UsbState 'Original fastboot'
Write-Host 'Sending temporary loader v2 (18D1:4EE0).'
Read-Fastboot "-s $id boot 1-loader.img" 45
Start-Sleep -Seconds 4
$ready = $false
for ($i=0; $i -lt 60; $i++) {
    Start-Sleep -Seconds 1
    if ($i -in @(3,18,38)) { Save-UsbState 'Waiting for U-Boot' }
    if ((Read-Fastboot 'devices') -notmatch '\sfastboot') { continue }
    $loader = Get-OnlyDevice
    if ((Read-Fastboot "-s $loader getvar version-bootloader") -match 'version-bootloader:\s*U-Boot') {
        $ready=$true
        break
    }
}
if (-not $ready) {
    Save-UsbState 'Timeout'
    throw 'U-Boot not detected. Second image withheld. See usb.log.'
}
Save-UsbState 'U-Boot verified'
Write-Host 'V6: After 15 seconds, swipe with two fingers, then tap Volume Up and Volume Down separately.'
Read-Fastboot "-s $loader boot 2-ram.img" 45
$logfile = 'probe-v6-' + (Get-Date -Format 'yyyyMMdd-HHmmss') + '.log'
Write-Host "Saving diagnostic samples to $logfile"
$limit = (Get-Date).AddSeconds(145)
$found = $false
$nextUsb = (Get-Date).AddSeconds(4)
while ((Get-Date) -lt $limit) {
    Start-Sleep -Milliseconds 500
    if ((Get-Date) -gt $nextUsb) {
        Save-UsbState 'Linux CDC 0525:A4A7'
        $nextUsb = (Get-Date).AddSeconds(12)
    }
    $new = @(Get-CimInstance Win32_SerialPort | Where-Object {
        $_.PNPDeviceID -match 'VID_0525&PID_A4A7' -and $_.DeviceID -notin $ports
    })
    if ($new.Count -eq 0) {
        $new = @(Get-CimInstance Win32_PnPEntity -Filter "Present = TRUE" | Where-Object {
            $_.PNPDeviceID -match 'VID_0525&PID_A4A7' -and $_.Name -match '\(COM\d+\)'
        } | ForEach-Object {
            if ($_.Name -match '\((COM\d+)\)' -and $Matches[1] -notin $ports) {
                [pscustomobject]@{ DeviceID=$Matches[1] }
            }
        })
    }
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
                $msg += " active_slot=$slot"
                Write-Host $msg
                Add-Content -Encoding ASCII -Path $logfile -Value $msg
            }
        }
    } catch [System.TimeoutException] { continue } catch { if ($found) { break } } finally { $serial.Dispose() }
}
if (-not $found) { throw 'No diagnostic line received. Do not flash. Return to Android bootloader.' }
Write-Host 'Serial capture ended. Confirm that Android starts normally.'
) { throw 'Cannot confirm current slot.' }
$slot = $Matches[1]
Write-Host "Original active slot: $slot"
$ports = @([System.IO.Ports.SerialPort]::GetPortNames())
Save-UsbState 'Original fastboot'
Write-Host 'Sending temporary loader v2 (18D1:4EE0).'
Read-Fastboot "-s $id boot 1-loader.img" 45
Start-Sleep -Seconds 4
$ready = $false
for ($i=0; $i -lt 60; $i++) {
    Start-Sleep -Seconds 1
    if ($i -in @(3,18,38)) { Save-UsbState 'Waiting for U-Boot' }
    if ((Read-Fastboot 'devices') -notmatch '\sfastboot') { continue }
    $loader = Get-OnlyDevice
    if ((Read-Fastboot "-s $loader getvar version-bootloader") -match 'version-bootloader:\s*U-Boot') {
        $ready=$true
        break
    }
}
if (-not $ready) {
    Save-UsbState 'Timeout'
    throw 'U-Boot not detected. Second image withheld. See usb.log.'
}
Save-UsbState 'U-Boot verified'
Write-Host 'V6: After 15 seconds, swipe with two fingers, then tap Volume Up and Volume Down separately.'
Read-Fastboot "-s $loader boot 2-ram.img" 45
$logfile = 'probe-v6-' + (Get-Date -Format 'yyyyMMdd-HHmmss') + '.log'
Write-Host "Saving diagnostic samples to $logfile"
$limit = (Get-Date).AddSeconds(145)
$found = $false
$nextUsb = (Get-Date).AddSeconds(4)
while ((Get-Date) -lt $limit) {
    Start-Sleep -Milliseconds 500
    if ((Get-Date) -gt $nextUsb) {
        Save-UsbState 'Linux CDC 0525:A4A7'
        $nextUsb = (Get-Date).AddSeconds(12)
    }
    $new = @(Get-CimInstance Win32_SerialPort | Where-Object {
        $_.PNPDeviceID -match 'VID_0525&PID_A4A7' -and $_.DeviceID -notin $ports
    })
    if ($new.Count -eq 0) {
        $new = @(Get-CimInstance Win32_PnPEntity -Filter "Present = TRUE" | Where-Object {
            $_.PNPDeviceID -match 'VID_0525&PID_A4A7' -and $_.Name -match '\(COM\d+\)'
        } | ForEach-Object {
            if ($_.Name -match '\((COM\d+)\)' -and $Matches[1] -notin $ports) {
                [pscustomobject]@{ DeviceID=$Matches[1] }
            }
        })
    }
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
                Add-Content -Encoding ASCII -Path $logfile -Value $msg
            }
        }
    } catch [System.TimeoutException] { continue } catch { if ($found) { break } } finally { $serial.Dispose() }
}
if (-not $found) { throw 'No diagnostic line received. Do not flash. Return to Android bootloader.' }
Write-Host 'Serial capture ended. Confirm that Android starts normally.'
