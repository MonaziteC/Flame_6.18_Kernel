# Windows PowerShell 5.1. Optional post-test capture. No log buffer clearing.
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath (Split-Path -Parent $PSScriptRoot)
$adb = (Get-Command adb.exe -CommandType Application -ErrorAction Stop).Source
$rows = @(& $adb devices | Where-Object { $_ -match '^\S+\s+(device|offline|unauthorized)\s*$' })
if ($rows.Count -ne 1 -or $rows[0] -notmatch '^(\S+)\s+device\s*$') { throw 'Connect one authorized Pixel 4 only.' }
$serial = $Matches[1]
if ((& $adb -s $serial shell getprop ro.product.device) -ne 'flame') { throw 'Expected flame.' }
$file = Join-Path (Get-Location) ('F11-audio-' + (Get-Date -Format 'yyyyMMdd-HHmmss') + '.txt')
$filter = 'Flame (normal|protected|F10|SAFE|VI|AFE)|gpio135|ter_mi2s|pinctrl.*(conflict|fail|request)|q6asm|q6routing|q6adm|cs35l36|arm-smmu|ASoC error|audio_hw_primary.*(fail|start_output|pcm|error)|AudioFlinger.*(error|fail|underrun)|audio.*avc: denied|avc: denied.*audio'
function Save-FlamePlayback {
    $ErrorActionPreference = 'Continue'
    $lines = @(& $adb -s $serial logcat -b all -d -v threadtime 2>&1 | Select-String -Pattern $filter)
    $rc = $LASTEXITCODE
    "logcat exit=$rc matches=$($lines.Count)" | Add-Content -Encoding UTF8 $file
    $lines | ForEach-Object { $_.Line } | Add-Content -Encoding UTF8 $file
    $dt = @(& $adb -s $serial shell "cat /proc/device-tree/soc/pinctrl@3100000/tert-mi2s-active-state/pins" 2>&1)
    if ($LASTEXITCODE -eq 0) {
        $pins = ($dt -join ' ').Replace([char]0,[char]32)
        "live DT pins $pins" | Add-Content -Encoding UTF8 $file
    } else {
        'live DT pins unavailable' | Add-Content -Encoding UTF8 $file
    }
    $mux = @(& $adb -s $serial shell "cat /sys/kernel/debug/pinctrl/*/pinmux-pins" 2>&1 | Select-String -Pattern '^pin (131|133|134|135) ')
    if ($mux.Count) { $mux | ForEach-Object { $_.Line } | Add-Content -Encoding UTF8 $file }
    else { 'pinmux debug view unavailable' | Add-Content -Encoding UTF8 $file }
    & $adb -s $serial shell dumpsys media.audio_flinger 2>&1 | Select-String -Pattern 'Output thread|outDevice|Output device|Frames written|Last write occurred|Underrun count|HAL frame count|[Mm]aster mute|[Mm]aster volume|[Ss]tandby:|[Ss]ignal power|[Dd][Bb][Ff][Ss]' | ForEach-Object { $_.Line } | Add-Content -Encoding UTF8 $file
    return [bool]($lines -match 'Flame (F10|normal|protected)|arm-smmu.*fault|ASoC error')
}
"Flame F11 host time $(Get-Date -Format o)" | Set-Content -Encoding UTF8 $file
& $adb -s $serial shell uname -a | Add-Content -Encoding UTF8 $file
$hit = Save-FlamePlayback
if (!$hit -and (& $adb -s $serial shell id -u) -eq '2000') {
    Write-Host 'No kernel playback markers visible. Temporary adb root gives authorized hosts root access. Trusted PC only.'
    if ((Read-Host 'Type YES to retry as root and restore afterwards, or Enter to skip') -ceq 'YES') {
        try {
            & $adb -s $serial root
            Start-Sleep 3
            & $adb -s $serial wait-for-device
            $hit = Save-FlamePlayback
        } finally {
            & $adb -s $serial unroot
            Start-Sleep 3
            if ((& $adb -s $serial shell id -u) -ne '2000') { Write-Warning 'Verify adb unroot manually.' }
        }
    }
}
if (!$hit) { Write-Warning 'No kernel playback markers found. See the capture status in the file.' }
Write-Host "Saved $file"
