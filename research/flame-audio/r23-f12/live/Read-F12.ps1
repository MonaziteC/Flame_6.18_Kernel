# Windows PowerShell 5.1. Read-only phone queries. Never change the mixer.
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$adb = Join-Path $PSScriptRoot 'adb.exe'
if (!(Test-Path -LiteralPath $adb)) { $adb = (Get-Command adb.exe -CommandType Application).Source }
$rows = @(& $adb devices | Where-Object { $_ -match '^\S+\s+(device|offline|unauthorized)\s*$' })
if ($rows.Count -ne 1 -or $rows[0] -notmatch '^(\S+)\s+device\s*$') { throw 'Connect one authorized Pixel 4 only.' }
$sn = $Matches[1]
function Read-FlameShell([string]$command) {
    $ErrorActionPreference = 'Continue'
    $r = @(& $adb -s $sn shell $command 2>&1 | ForEach-Object { "$_" })
    if ($LASTEXITCODE -ne 0 -and !$r.Count) { return 'unavailable' }
    return $r
}
if ((Read-FlameShell 'getprop ro.product.device') -ne 'flame') { throw 'Only Pixel 4 flame supported.' }
$uid0 = Read-FlameShell 'id -u'
if ($uid0 -notin @('2000','0')) { throw 'Cannot verify adb identity.' }
$file = Join-Path $PSScriptRoot ('F12-live-' + (Get-Date -Format 'yyyyMMdd-HHmmss') + '.txt')
function Write-FlameRecord($value) { $value | Out-File -FilePath $file -Encoding utf8 -Append }
function Read-FlamePins {
    $pins = ((Read-FlameShell 'cat /proc/device-tree/soc*/pinctrl@3100000/tert-mi2s-active-state/pins') -join ' ').Replace([char]0,[char]32)
    $mux = @(Read-FlameShell 'cat /sys/kernel/debug/pinctrl/*3100000*/pinmux-pins' | Where-Object { $_ -match '^pin (131|133|134|135) |Permission denied|No such file' })
    Write-FlameRecord "Live tree $pins"
    Write-FlameRecord $mux
    $n = @($mux | Where-Object { $_ -match '^pin (131|133|134|135) .*function ter_mi2s ' }).Count
    Write-FlameRecord "TERT pinmux lines confirmed=$n of 4"
    Write-Host "Live tree $pins"
    Write-Host "Confirmed TERT pinmux lines $n/4"
    return ($pins -match 'gpio135' -and $n -eq 4)
}
function Wait-FlameDevice {
    for ($i=0;$i -lt 16;$i++) {
        Start-Sleep -Seconds 1
        if ((Read-FlameShell 'getprop ro.product.device') -eq 'flame') { return }
    }
    throw 'Device did not reconnect.'
}
function Read-FlameStream {
    $pcm = @(Read-FlameShell 'for s in /proc/asound/card0/pcm*p/sub0/status; do echo "$s"; cat "$s"; done')
    Write-FlameRecord $pcm
    return [bool]($pcm -match 'RUNNING')
}
function Read-FlameMixer {
    $mix = @(Read-FlameShell 'dumpsys media.audio_flinger')
    $tracks = $false
    foreach ($l in $mix) {
        if ($l -match '^\s*Output thread') { $tracks = $false }
        if ($l -match '(?i)tracks? of which|active tracks:|\bActive\b.*\bSession\b') { $tracks = $true }
        if ($l -match '^\s*$|^\s*(?:Effect Chains|Audio patches|FastMixer|Record thread)') { $tracks = $false }
        if ($l -match '(?i)^\s*(Output thread|Output devices|Standby:|Master mute|Master volume|Frames written|Last write occurred|Normal mixer raw underrun|Signal power history|HAL frame count)|\bdBFS\b|\btracks? of which' -or
            ($tracks -and $l -match '^\s*(?:[0-9#*+\-]|Id\b|Name\b|Active\b)' -and $l -notmatch '[/@]')) {
            Write-FlameRecord $l
        }
    }
}
$requested = $false
try {
    Write-FlameRecord "F12 live, uid=$uid0"
    Write-FlameRecord (Read-FlameShell 'uname -a')
    Write-FlameRecord ("SELinux=" + ((Read-FlameShell 'getenforce') -join ' '))
    $pinsOK = Read-FlamePins
    $alsa = (Read-FlameShell 'cat /proc/asound/cards') -join ' '
    if ($uid0 -eq '2000' -and (!$pinsOK -or $alsa -notmatch '\d+\s+\[')) {
        Write-Host 'Pin or PCM access incomplete. Temporary adb root allows root access for authorized hosts. Trusted PC only.'
        if ((Read-Host 'YES for temporary adb root, Enter to skip') -ceq 'YES') {
            $requested = $true
            & $adb -s $sn root
            Wait-FlameDevice
            $now = Read-FlameShell 'id -u'
            Write-FlameRecord "After reconnect uid=$now"
            $pinsOK = Read-FlamePins
        }
    }
    Write-FlameRecord (Read-FlameShell 'cat /proc/asound/cards')
    Write-Host 'Select a built-in ringtone on the phone now and adjust volume +/-. Keep this window open.'
    $end = (Get-Date).AddSeconds(35)
    $seen = 0
    $next = Get-Date
    do {
        Write-FlameRecord ("Sample " + (Get-Date -Format 'HH:mm:ss.fff'))
        $active = Read-FlameStream
        if ($active) { $seen++ }
        $nowt = Get-Date
        if ($active -or $nowt -ge $next) {
            Read-FlameMixer
            $next = $nowt.AddSeconds(5)
        }
        Start-Sleep -Milliseconds 1200
    } while ((Get-Date) -lt $end)
    Write-FlameRecord "Active PCM samples seen=$seen"
    Write-FlameRecord "=== dmesg Flame/audio/cs35l36/q6 ==="
    $dmesg = @(Read-FlameShell 'dmesg' | Where-Object { $_ -match 'Flame|q6asm|q6adm|q6afe|cs35l36|smmu|ter_mi2s|tert-mi2s|VOL_CTRL|RTAC_AUDVOL' })
    Write-FlameRecord $dmesg
    $volAck = @($dmesg | Where-Object { $_ -match 'Flame F12 ASM VOL_CTRL unity gain=0x2000 mute=0 ACK' }).Count
    $pcmNz = @($dmesg | Where-Object { $_ -match 'Flame F12 PCM non-zero samples verified' }).Count
    $t40Err = @($dmesg | Where-Object { $_ -match 'type=40 .*ret=-95' }).Count
    Write-FlameRecord "F12 summary: VOL_CTRL_ACK=$volAck PCM_NONZERO=$pcmNz TYPE40_EOPNOTSUPP=$t40Err"
    Write-Host "Saved $file"
    Write-Host "F12 summary: VOL_CTRL_ACK=$volAck PCM_NONZERO=$pcmNz TYPE40_EOPNOTSUPP=$t40Err"
} finally {
    if ($requested) {
        & $adb -s $sn unroot | Out-Null
    }
}
