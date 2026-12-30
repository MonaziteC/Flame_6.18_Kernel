# Pixel 4 F7 in-memory audio policy repair. Windows PowerShell 5.1.
$ErrorActionPreference='Stop'
$log=Join-Path $PSScriptRoot ('Flame-Repair-'+(Get-Date -Format 'yyyyMMdd-HHmmss-fff')+'.txt')
$adb=Join-Path $PSScriptRoot 'adb.exe'
$bin=Join-Path $PSScriptRoot 'flame-range'
$remote='/data/local/tmp/flame-range-'+[guid]::NewGuid().ToString('N')
$pushed=$false
function Record($v){ $v | Out-File -LiteralPath $log -Encoding utf8 -Append }
function Say($v){ Record $v; Write-Host $v }
function Shell([string]$command) {
    $ErrorActionPreference='Continue'
    $lines=@(& $adb -s $sn shell $command 2>&1 | ForEach-Object {"$_"})
    if ($LASTEXITCODE -ne 0) {Record $lines; throw "ADB failed: $command ($LASTEXITCODE)"}
    return $lines
}
function Read-FlameGroup([string]$name) {
    $lines=@(Shell 'dumpsys media.audio_policy')
    $match=@($lines | Select-String -Pattern "^\s*-AUDIO_STREAM_$name\s+\(id:\s*\d+\)" -Context 0,18)
    if ($match.Count -ne 1) {throw "Cannot identify $name group"}
    $block=$match[0].Line+"`n"+($match[0].Context.PostContext -join "`n")
    $block=($block -split '(?m)\r?\n\s*-AUDIO_STREAM_')[0]
    Record $block
    if ($block -notmatch '(?m)^\s*(?:true|false)\s+(-?\d+)\s+(-?\d+)\s+([^\r\n]*)') {throw "No $name index range"}
    return [pscustomobject]@{Min=[int]$Matches[1];Max=[int]$Matches[2];Idx=$Matches[3]}
}
function UserLevel([string]$name,[int]$limit){
    $audio=@(Shell 'dumpsys audio')
    $entry=@($audio|Select-String "^\s*- STREAM_${name}:" -Context 0,6)
    if($entry.Count -ne 1){throw "Missing STREAM_$name"}
    $v=$entry[0].Context.PostContext -join "`n"
    Record $v
    if ($v -notmatch 'Muted:\s*false' -or $v -notmatch 'Muted Internally:\s*false' -or $v -notmatch 'Min:\s*0\b' -or $v -notmatch "Max:\s*$limit\b" -or $v -notmatch 'streamVolume:\s*(\d+)') {throw "Unexpected or muted $name"}
    $level=[int]$Matches[1]
    if ($level -lt 1 -or $level -gt $limit){throw "Invalid $name level"}
    if (!($audio -match 'mode \(internal\)\s*=\s*NORMAL') -or !($audio -match 'zen mode:\s*ZEN_MODE_OFF')) {throw 'Check silent mode and Do Not Disturb.'}
    return $level
}
function CheckServer {
    if ((Shell 'pidof audioserver') -ne $server) {throw 'Audio server changed. Re-run after it settles.'}
}
function Repair([string]$name,[int]$stream,[int]$limit,[int]$cap){
    CheckServer
    $g=Read-FlameGroup $name
    Say "$name before $($g.Min)..$($g.Max) $($g.Idx)"
    if ($g.Min -eq 0 -and $g.Max -eq $limit -and $g.Idx -match '(?:^|,\s*)0*2\s*:\s*0*[1-9]') {Say "$name already has a speaker index. Skipping.";return}
    $unset=($g.Min -eq -1 -and $g.Max -eq -1)
    $partial=($g.Min -eq 0 -and $g.Max -eq $limit)
    if((!$unset -and !$partial) -or $g.Idx.Trim() -notmatch '^40000000\s*:\s*0+,?$'){throw "$name is not the observed unset F7 state."}
    $level=UserLevel $name $limit
    CheckServer
    if($unset){ Say (Shell "$remote $stream 0") }
    $g=Read-FlameGroup $name
    if ($g.Min -ne 0 -or $g.Max -ne $limit) {throw "Range not accepted by $name"}
    $level=[Math]::Min([int]$level,[int](UserLevel $name $limit))
    $target=[Math]::Min([int]$level,$cap)
    CheckServer
    Say (Shell "$remote $stream $target")
    $g=Read-FlameGroup $name
    CheckServer
    if ($g.Min -ne 0 -or $g.Max -ne $limit -or $g.Idx -notmatch "(?:^|,\s*)0*2\s*:\s*0*$target\b") {throw "$name speaker index not verified"}
    Say "$name VERIFIED 0..$limit speaker=$target"
}
try {
    Say "F7 temporary policy repair $(Get-Date -Format o)"
    $hash='64add4e0dac92b9fe26b697cc85aef5c2947cf3555664be08e2c8e69679c7215'
    if ((Get-FileHash -LiteralPath $bin -Algorithm SHA256).Hash -ine $hash) {throw 'Wrong helper hash'}
    $rows=@(& $adb devices | Where-Object {$_ -match '^\S+\s+(device|offline|unauthorized)\s*$'})
    if ($rows.Count -ne 1 -or $rows[0] -notmatch '^(\S+)\s+device\s*$') { throw 'Connect just one authorized Pixel 4.' }
    $sn=$Matches[1]
    if ((Shell 'getprop ro.product.device') -ne 'flame' -or (Shell 'getprop sys.boot_completed') -ne '1' -or (Shell 'uname -r') -notlike '6.18.39-4k-g3dd93d5f1d92*' -or (Shell 'getenforce') -ne 'Enforcing') { throw 'Unexpected phone, kernel, security mode or boot incomplete.' }
    if ((Shell 'sha256sum /vendor/etc/audio_policy_volumes.xml') -notmatch '^d9f9106c360964aa961fe7676c3df2234584a040385d7a3e8fd52f18a6adc02e\s') { throw 'Not F7 XML.' }
    $server=Shell 'pidof audioserver'
    if ($server -notmatch '^\d+$'){throw 'No single audioserver.'}
    Record (Shell 'id -u; uname -a; getprop ro.build.version.sdk; cat /proc/uptime')
    Record @(Shell 'dumpsys audio'|Where-Object {$_ -match 'onReinitVolumes|initStreamVolume|volume group -1|init min/max|onAudioServerDied|volume range init'}|Select-Object -Last 35)
    Record @(Shell 'logcat -d -t 3000 -b system -b main'|Where-Object {$_ -match 'initStreamVolume|init min/max|Invalid group id|onReinitVolumes|setMinVolumeIndexForGroup|setMaxVolumeIndexForGroup'}|Select-Object -Last 25)
    & $adb -s $sn push $bin $remote
    if ($LASTEXITCODE -ne 0){throw 'Push failed'}
    $pushed=$true
    if ((Shell "sha256sum $remote") -notmatch "^$hash\s"){throw 'Remote hash failed'}
    Shell "chmod 700 $remote"
    Repair 'RING' 2 7 2
    try {Repair 'MUSIC' 3 25 4} catch { Say "MUSIC skipped or incomplete: $_" }
    [void](Read-Host 'Open the ringtone list. Press ENTER here when ready')
    Say 'PLAY NOW - tap a built-in ringtone for 15 seconds. Keep volume low.'
    $end=(Get-Date).AddSeconds(15)
    $seen=0
    do {
        $mix=@(Shell 'dumpsys media.audio_flinger')
        $tracks=@($mix | Where-Object {$_ -match '^\s*\d+\s+yes\s+\d+/'})
        Record @( $mix | Where-Object {$_ -match 'PortVol|^\s*Output devices:|writeErrors|^\s*Frames written|^\s*\d+\s+yes\s+\d+/'})
        $seen+=$tracks.Count
        Start-Sleep -Milliseconds 750
    } while ((Get-Date) -lt $end)
    CheckServer
    $g=Read-FlameGroup 'RING'
    Say "RING after preview $($g.Min)..$($g.Max) $($g.Idx) active track samples=$seen"
    try { Record @(Shell 'logcat -d -b kernel -t 1500' | Where-Object {$_ -match 'Flame F12 PCM|ASM RUN|unmute readback|VOL_CTRL|Permission denied'}|Select-Object -Last 30) } catch { Record "Kernel log unavailable" }
} catch {Say "STOP $_"}
finally {
    if($pushed){try {Shell "rm -f $remote"} catch {Say "Cleanup failed: $remote"}}
    Write-Host "Log: $log"
}
