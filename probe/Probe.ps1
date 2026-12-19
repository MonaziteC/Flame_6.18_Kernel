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
if ($slotInfo -notmatch '(?m)current-slot:\s*([ab])\s*$') { throw 'Cannot confirm current slot.' }
$slot = $Matches[1]
if ($slot -ne 'b') { throw 'V18 needs active slot b. Stop and report slot. Do not switch.' }
Write-Host "Original active slot: $slot"
. (Join-Path $PSScriptRoot 'UsbCapture.ps1')
$adbPath=Get-FlameAdb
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
Write-Host 'V18: PixelOS startup attempt. USB may disconnect. No scheduled reboot. A panic may hold the screen for 30s.'
Read-Fastboot "-s $loader boot 2-ram.img" 45
$logfile='boot-v18-'+(Get-Date -Format 'yyyyMMdd-HHmmss')+'.log'
$limit=(Get-Date).AddSeconds(300)
$earlyUntil=(Get-Date).AddSeconds(50)
$writer=[IO.StreamWriter]::new((Join-Path $PSScriptRoot $logfile),$false,[Text.Encoding]::UTF8)
$writer.AutoFlush=$true
$runId=''; $lastState=''; $lastReport=Get-Date; $nextAndroid=Get-Date; $lastProbe=$false; $desktopSince=$null; $stableCount=0
try {
    while ((Get-Date) -lt $limit) {
        if (!$runId -and (Get-Date) -lt $earlyUntil) {
            $new=@()
            try {
                $new=@(Get-CimInstance Win32_SerialPort -OperationTimeoutSec 2 |
                    Where-Object { $_.PNPDeviceID -match 'VID_0525&PID_A4A7' -and $_.DeviceID -notin $ports } |
                    ForEach-Object { $_.DeviceID })
                if (!$new.Count) {
                    $new=@(Get-CimInstance Win32_PnPEntity -Filter 'Present = TRUE' -OperationTimeoutSec 3 |
                        Where-Object { $_.PNPDeviceID -match 'VID_0525&PID_A4A7' -and $_.Name -match '\(COM\d+\)' } |
                        ForEach-Object { if ($_.Name -match '\((COM\d+)\)' -and $Matches[1] -notin $ports) { $Matches[1] } })
                }
            } catch { $new=@() }
            if ($new.Count -eq 1) {
                $serial=New-Object System.IO.Ports.SerialPort($new[0],115200)
                $serial.ReadTimeout=900; $serial.DtrEnable=$true
                try {
                    $serial.Open()
                    $msg=$serial.ReadLine().Trim()
                    if ($msg -cmatch '^FLAME18 RUN ([0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12})$') {
                        $runId=$Matches[1]; $writer.WriteLine($msg)
                        Write-Host 'Early boot identified. Waiting for normal Android USB authorization.'
                    }
                } catch {} finally { $serial.Dispose() }
            }
        } elseif (!$runId) {
            Write-Warning 'Early USB boot ID not observed. Cannot associate later Android records with this test.'
            break
        } elseif (!$adbPath) {
            Write-Warning 'No Android platform-tools adb found. Early CDC ended; no live Android state collected.'
            break
        } elseif ((Get-Date) -ge $nextAndroid) {
            $s=Get-FlameLive $adbPath $runId
            $nextAndroid=(Get-Date).AddSeconds(5)
            if ($s) {
                $lastProbe=$true
                if ($s -ne $lastState -or ((Get-Date)-$lastReport).TotalSeconds -ge 30) {
                    $writer.WriteLine("$(Get-Date -Format o) $s"); Write-Host $s
                    $lastState=$s; $lastReport=Get-Date
                }
                if ($s -cmatch '^V18LIVE boot=1 sf=running binder=1 home=1 focus=1 zygote=running anim=stopped ') {
                    if ($null -eq $desktopSince) { $desktopSince=Get-Date }
                    $stableCount++
                    $registered=$s -cmatch ' keystore_binder=1 listeners=1 km40_default=1 km41_strongbox=1
            }
        }
        Start-Sleep -Milliseconds 250
    }
} finally { $writer.Dispose(); Write-Host "Saved $logfile" }
if ($runId -and !$lastProbe) { Write-Warning 'No authorized enforcing Android transport for this boot. CDC silence alone is not a device reboot. Matching retained records, if available, can be checked via LastBoot.ps1 after recovery.' }

                    if (($stableCount -ge 3 -and $registered) -or ((Get-Date)-$desktopSince).TotalSeconds -ge 30) {
                        $writer.WriteLine("$(Get-Date -Format o) $s")
                        Write-Host "Desktop samples=$stableCount. Security registration observed together=$registered. Hardware operations untested."
                        break
                    }
                } else { $desktopSince=$null; $stableCount=0 }
            } else {
                $desktopSince=$null; $stableCount=0
            }
        }
        Start-Sleep -Milliseconds 250
    }
} finally { $writer.Dispose(); Write-Host "Saved $logfile" }
if ($runId -and !$lastProbe) { Write-Warning 'No authorized enforcing Android transport for this boot. CDC silence alone is not a device reboot. Matching retained records, if available, can be checked via LastBoot.ps1 after recovery.' }
