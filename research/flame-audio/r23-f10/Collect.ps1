# Windows PowerShell 5.1. Optional post-test capture. No log buffer clearing.
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath (Split-Path -Parent $PSScriptRoot)
$adb = (Get-Command adb.exe -CommandType Application -ErrorAction Stop).Source
$rows = @(& $adb devices | Where-Object { $_ -match '^\S+\s+(device|offline|unauthorized)\s*$' })
if ($rows.Count -ne 1 -or $rows[0] -notmatch '^(\S+)\s+device\s*$') { throw 'Connect one authorized Pixel 4 only.' }
$serial = $Matches[1]
if ((& $adb -s $serial shell getprop ro.product.device) -ne 'flame') { throw 'Expected flame.' }
$file = Join-Path (Get-Location) ('F10-audio-' + (Get-Date -Format 'yyyyMMdd-HHmmss') + '.txt')
$filter = 'Flame (normal|protected|F10|VI|AFE)|q6asm|q6routing|q6adm|cs35l36|arm-smmu|ASoC error|audio_hw_primary.*(fail|start_output|pcm|error)|AudioFlinger.*(error|fail|underrun)|audio.*avc: denied|avc: denied.*audio'
function Save-FlamePlayback {
    $ErrorActionPreference = 'Continue'
    $lines = @(& $adb -s $serial logcat -b all -d -v threadtime 2>&1 | Select-String -Pattern $filter)
    $rc = $LASTEXITCODE
    "logcat exit=$rc matches=$($lines.Count)" | Add-Content -Encoding UTF8 $file
    $lines | ForEach-Object { $_.Line } | Add-Content -Encoding UTF8 $file
    return [bool]($lines -match 'Flame (F10|normal|protected)|arm-smmu.*fault|ASoC error')
}
"Flame F10 host time $(Get-Date -Format o)" | Set-Content -Encoding UTF8 $file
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
