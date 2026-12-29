$ErrorActionPreference='Stop'
function Mock-Adb {
 if ($args[0] -eq 'devices'){if($script:step){return "FLAME618`tdevice"};return 'List of devices attached'}
 if ($args[3] -match '^echo'){return 'flame _b 1 2000 130.05 443.22'}
 if ($args[-1] -eq 'android.settings.SOUND_SETTINGS' -and $script:step -eq 3){$script:step++;return 'Settings opened'}
 throw 'Bad adb operation'
}
function powershell.exe {
 $stage=@('kit/Probe.ps1','Prepare-PersistReadOnly-R21.ps1','Enable-Sound.ps1')[$script:step]
 if (!$args[4].EndsWith($stage)){throw "wrong stage $args"}
 $script:step++
}
function Start-Sleep {}
$script:step=0
$global:LASTEXITCODE=0
$src=(Get-Content result22h/Start-Sound.ps1 -Raw).Replace('exit 0','').Replace('(Get-Command adb.exe -CommandType Application).Source',"'Mock-Adb'").Replace('Set-Location -LiteralPath $PSScriptRoot','')
$src=$src.Replace('$PSScriptRoot', "'/tmp'")
Invoke-Expression $src
if($script:step -ne 4){throw 'Missing stage'}
'Mock successful'
