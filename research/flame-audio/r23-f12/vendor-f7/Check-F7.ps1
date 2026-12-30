# Read-only. No adb root, volume changes, service restarts or automatic playback.
$ErrorActionPreference = 'Stop'
$adb = Join-Path $PSScriptRoot 'adb.exe'
$rows = @(& $adb devices | Where-Object { $_ -match '^\S+\s+(device|offline|unauthorized)\s*$' })
if ($rows.Count -ne 1 -or $rows[0] -notmatch '^(\S+)\s+device\s*$') { throw 'Connect one authorized Pixel 4.' }
$sn = $Matches[1]
if ((& $adb -s $sn shell getprop ro.product.device) -ne 'flame') { throw 'Only flame supported.' }
$file = Join-Path $PSScriptRoot ('F7-check-'+(Get-Date -Format 'yyyyMMdd-HHmmss')+'.txt')
function Read-Flame([string]$command) {
    $ErrorActionPreference = 'Continue'
    & $adb -s $sn shell $command 2>&1 | ForEach-Object { "$_" }
}
function Save-Flame($lines) { $lines | Out-File -FilePath $file -Append -Encoding utf8 }
Save-Flame 'F7 policy + F12 playback'
Save-Flame (Read-Flame 'uname -a; getenforce; getprop ro.boot.slot_suffix; getprop sys.boot_completed')
$xml = (Read-Flame 'sha256sum /vendor/etc/audio_policy_volumes.xml') -join ' '
Save-Flame $xml
if ($xml -match '^d9f9106c360964aa961fe7676c3df2234584a040385d7a3e8fd52f18a6adc02e\s') { Write-Host 'F7 XML matches.' }
else { Write-Warning 'Live F7 XML not verified. Check the saved status.' }
$policy = @(Read-Flame 'dumpsys media.audio_policy')
Save-Flame @($policy | Select-String -Pattern 'AUDIO_STREAM_(ASSISTANT|RING|MUSIC)\b|Index Min|Index Max|Permission Denial' -Context 0,2 | ForEach-Object { $_.ToString() })
Write-Host 'Preview a built-in ringtone now. Capturing for about 15 seconds.'
for($i=0;$i -lt 5;$i++) {
    Start-Sleep -Seconds 3
    Save-Flame (Get-Date -Format o)
    Save-Flame @(Read-Flame 'dumpsys media.audio_flinger' | Where-Object { $_ -match 'PortVol|PortMuted|writeErrors|frames written|last write occurred|master mute|master volume|signal power history|output devices|tracks of which|\bnan\b|\-inf\b|Permission Denial' })
}
$events = @(Read-Flame 'logcat -b all -d -v threadtime' | Where-Object { $_ -match 'Flame (F12|normal PCM|normal ASM RUN|protected paired amp|SAFE 514)|Failed to init min/max|initStreamVolume failed|Invalid group id|StreamHAL.*Error.*write|arm-smmu.*fault|ASoC error' } | Select-Object -Last 180)
Save-Flame $events
if (!($events -match 'Flame F12 PCM')) { Save-Flame 'No PCM marker visible. Signal content unknown.' }
Write-Host "Saved $file"
