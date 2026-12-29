$ErrorActionPreference='Stop'
Set-Location -LiteralPath $PSScriptRoot
$adb=(Get-Command adb.exe -CommandType Application).Source
$serial='FLAME618'
function Invoke-Stage([string]$File,[string[]]$Options) {
    & powershell.exe -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PSScriptRoot $File) @Options
    if ($LASTEXITCODE -ne 0) { throw "Failed: $File. Stop." }
}
function Test-Ready([string]$State) {
    return $State.Trim() -cmatch '^flame _b 1 2000 (12[0-9]|1[3-9][0-9]|[2-9][0-9]{2}|[1-9][0-9]{3,})([.][0-9]+)? [0-9]+([.][0-9]+)?$'
}
function Get-PhoneState {
    $line=& $adb -s $serial shell 'echo $(getprop ro.product.device) $(getprop ro.boot.slot_suffix) $(getprop sys.boot_completed) $(id -u) $(cat /proc/uptime)' 2>$null
    if ($LASTEXITCODE -eq 0) {return [string]$line}
    return ''
}
if ((& $adb devices) -match '^FLAME618\s') { throw 'FLAME618 is already attached. Start from the original bootloader.' }
Invoke-Stage 'kit\Probe.ps1' @('-Boot')
Write-Host '请解锁手机，保持 USB 连接。正在等系统完成启动且运行满 120 秒。'
$timer=[Diagnostics.Stopwatch]::StartNew()
$ready=$false
while($timer.Elapsed.TotalSeconds -lt 360) {
    Start-Sleep -Seconds 3
    if ((& $adb devices) -match '^FLAME618\s+device\s*$') {
        if (Test-Ready (Get-PhoneState)) {$ready=$true;break}
    }
}
if (!$ready) {throw 'No ready flame slot b with authorized ADB shell. No initialization.'}
Write-Host '正在准备原机校准并启动音频服务，暂时不要播放。'
Invoke-Stage 'Prepare-PersistReadOnly-R21.ps1' @('-Serial',$serial,'-Root','-PrepareReadonlyPersist')
Invoke-Stage 'Enable-Sound.ps1' @('-Serial',$serial,'-Root','-StartNormalHal')
if (!(Test-Ready (Get-PhoneState))) {throw 'Check USB and adb uid. Expected shell uid 2000.'}
Write-Host 'READY  音频服务已准备好。请先把铃声音量调至一格，再自行点选手机铃声。' -ForegroundColor Green
& $adb -s $serial shell am start --user 0 -a android.settings.SOUND_SETTINGS
if ($LASTEXITCODE -ne 0) {Write-Host '请手动打开设置中的声音和振动。'}
exit 0
