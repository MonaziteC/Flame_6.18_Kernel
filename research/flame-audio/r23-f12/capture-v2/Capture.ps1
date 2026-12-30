$ErrorActionPreference='Stop'
$file=Join-Path $PSScriptRoot ('Flame-Audio-'+(Get-Date -Format 'yyyyMMdd-HHmmss-fff')+'.txt')
function Write-FlameRecord($value) { $value | Out-File -LiteralPath $file -Encoding utf8 -Append }
Write-FlameRecord "Pixel 4 audio capture v2 $(Get-Date -Format o)"
Write-Host "Log: $file"
$adb=Join-Path $PSScriptRoot 'adb.exe'
$requested=$false
function Read-FlameShell([string]$command) {
    $ErrorActionPreference = 'Continue'
    $r = @(& $adb -s $sn shell $command 2>&1 | ForEach-Object { "$_" })
    if ($LASTEXITCODE -ne 0 -and !$r.Count) { return 'unavailable' }
    return $r
}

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
        if ($l -match '(?i)PortVol|PortMuted|writeErrors|^\s*(Output thread|Output devices|Standby:|Master mute|Master volume|Frames written|Last write occurred|Normal mixer raw underrun|Signal power history|HAL frame count)|\bdBFS\b|\btracks? of which' -or
            ($tracks -and $l -match '^\s*(?:[0-9#*+\-]|Id\b|Name\b|Active\b)')) {
            Write-FlameRecord $l
        }
    }
}

function AudioEvents {
    Read-FlameShell 'logcat -b all -d -t 5000 -v threadtime' | Where-Object {$_ -match 'Failed to init min/max|initStreamVolume|Invalid group id|StreamHAL.*write|out_standby_locked_by_stream|out_write:|pcm_write|start_output_stream|select_devices:|audio_hw_primary.*(failed|error)|audio.*avc: denied|avc: denied.*audio|AudioFlinger.*(write|error|underrun)|Permission denied'}
}
function KernelAudio {
    Read-FlameShell 'dmesg' | Where-Object {$_ -match 'Flame (F12|normal|SAFE|protected|audio|ASM|AFE|ADM|VI|PCM)|q6asm|q6adm|q6afe|cs35l36|smmu.*fault|ter_mi2s|tert-mi2s|VOL_CTRL|RTAC_AUDVOL|ASoC|Permission denied|Operation not permitted|unavailable'}
}
try {
    if (!(Test-Path -LiteralPath $adb)) { throw 'Extract into platform-tools with adb.exe.' }
    $rows=@(& $adb devices | Where-Object {$_ -match '^\S+\s+(device|offline|unauthorized)\s*$'})
    if ($rows.Count -ne 1 -or $rows[0] -notmatch '^(\S+)\s+device\s*$') { throw 'Connect just one authorized device.' }
    $sn=$Matches[1]
    if ((Read-FlameShell 'getprop ro.product.device') -ne 'flame') { throw 'Only Pixel 4 flame.' }
    $uid0=Read-FlameShell 'id -u'
    Write-FlameRecord "uid=$uid0"
    if ($uid0 -notin @('2000','0')) {throw 'Unexpected adb identity.'}
    if ($uid0 -eq '2000') {
        Write-Host 'Temporary adb root grants authorized hosts full access. Trusted PC only. Keep this open for unroot.'
        if ((Read-Host 'YES for temporary adb root, Enter for limited capture') -ceq 'YES') {
            $requested=$true
            & $adb -s $sn root
            Wait-FlameDevice
        }
    }
    Write-FlameRecord (Read-FlameShell 'id -u; uname -a; getenforce; getprop ro.boot.slot_suffix; getprop init.svc.audioserver; getprop init.svc.vendor.audio-hal; cat /proc/uptime; cat /proc/asound/cards')
    $xml=(Read-FlameShell 'sha256sum /vendor/etc/audio_policy_volumes.xml') -join ' '
    Write-FlameRecord $xml
    if ($xml -match '^d9f9106c360964aa961fe7676c3df2234584a040385d7a3e8fd52f18a6adc02e\s') {$msg='F7 XML MATCH'} else {$msg='F7 XML NOT VERIFIED'}
    Write-Host $msg
    Write-FlameRecord $msg
    Write-FlameRecord @(Read-FlameShell 'dumpsys media.audio_policy' | Select-String 'AUDIO_STREAM_(ASSISTANT|RING|MUSIC)\b|Index Min|Index Max|Permission Denial' -Context 0,3 | ForEach-Object {$_.ToString()})
    Write-FlameRecord @(Read-FlameShell 'dumpsys audio' | Select-String 'Ringer mode|STREAM_RING:|STREAM_MUSIC:|mRingerMode|mZenMode|mMasterMute' -Context 0,5 | ForEach-Object {$_.ToString()})
    Write-FlameRecord 'PREVIOUS EVENTS'
    Write-FlameRecord @(AudioEvents | Select-Object -Last 60)
    Write-FlameRecord @(KernelAudio | Select-Object -Last 100)
    [void](Read-Host 'Open ringtone list. Press ENTER here when ready, then tap a built-in ringtone twice a few seconds apart')
    $t=(Read-FlameShell 'cat /proc/uptime') -join ' '
    Write-FlameRecord "BEGIN uptime=$t"
    Write-Host 'PLAY NOW - preview ringtones for 20 seconds.'
    $end=(Get-Date).AddSeconds(20)
    $seen=0
    $n=0
    do {
        Write-FlameRecord ("Sample "+(Get-Date -Format 'HH:mm:ss.fff'))
        $active=Read-FlameStream
        if ($active) { $seen++ }
        Read-FlameMixer
        if ($n -eq 0 -or ($active -and $seen -eq 1)) { $null=Read-FlamePins }
        $n++
        Start-Sleep -Milliseconds 850
    } while ((Get-Date) -lt $end)
    Write-FlameRecord "Snapshots=$n RUNNING=$seen"
    Write-FlameRecord (Read-FlameShell 'cat /proc/uptime')
    Write-FlameRecord 'RECENT HAL (may include earlier events)'
    Write-FlameRecord @(AudioEvents | Select-Object -Last 240)
    Write-FlameRecord 'KERNEL (compare timestamp to BEGIN uptime)'
    Write-FlameRecord @(KernelAudio | Select-Object -Last 400)
    Write-FlameRecord 'END'
} catch {
    Write-FlameRecord "STOP $_"
    Write-Host "STOP $_"
} finally {
    if ($requested) {
        & $adb -s $sn unroot
        try {
            Wait-FlameDevice
            if ((Read-FlameShell 'id -u') -ne '2000') { throw 'not restored' }
            Write-FlameRecord 'Restored UID 2000'
        } catch {Write-Warning 'Reconnect and run adb unroot'; Write-FlameRecord 'Check adb unroot manually'}
    }
    Write-Host "Saved $file"
}

