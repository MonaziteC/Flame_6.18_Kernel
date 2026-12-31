#requires -Version 5.1
# Host-only nonce/atomic-publication fixture. No ADB, no phone. The mocked
# Poll-Sensors exists solely in this file, never in the production guard.
$ErrorActionPreference='Stop';Set-StrictMode -Version Latest
$tok=$null;$err=$null
$ast=[System.Management.Automation.Language.Parser]::ParseFile((Join-Path $PSScriptRoot 'SensorGuard.ps1'),[ref]$tok,[ref]$err)
if(@($err).Count){throw 'Guard source syntax failure'}
foreach($name in @('Need','Write-Atomic','Guard-Record','Guard-Status','Guard-Requests','Guard-Ready')){
 $f=@($ast.FindAll({param($a) $a -is [System.Management.Automation.Language.FunctionDefinitionAst] -and $a.Name -ceq $name},$true))
 if($f.Count -ne 1){throw 'Missing/duplicate guard function'}
 . ([scriptblock]::Create($f[0].Extent.Text))
}
$OutputDir=Join-Path ([IO.Path]::GetTempPath()) ('flame-r11-guard-fixture-'+[guid]::NewGuid().ToString('N'))
[void](New-Item -ItemType Directory -Path $OutputDir)
$KernelRelease='synthetic-r11';$base=[ordered]@{boot='test';uid='0';slot='_b';procs=@{system_server=@{pid='100';start_ticks=1000};hal=@{pid='101';start_ticks=1001}}}
$baselineTable=@{sha256='synthetic-test-only'};$stages=@('before-gate','after-gate','after-core','after-decoder','after-native')
$script:accepted=@();$doneNonces=@{};$script:windowComplete=$false;$script:mockPolls=0;$clock=[Diagnostics.Stopwatch]::StartNew()
function Poll-Sensors([bool]$Full){Need $Full 'stage must full poll';$script:mockPolls++;return @{uptime=500}}
function Check-Live {}
function Make-Request([string]$Stage){$nonce=[guid]::NewGuid().ToString('N');Write-Atomic ('guard-request-'+$nonce+'.json') @{nonce=$nonce;stage=$Stage};return $nonce}
function Expect-Reject([scriptblock]$Action,[string]$Why){$caught=$false;try{[void](& $Action)}catch{$caught=$_.Exception.Message -match [regex]::Escape($Why)};Need $caught ('expected reject '+$Why)}
try{
 $n=Make-Request 'before-gate';Need (Guard-Requests 'OBSERVING') 'early stage not handled'
 $j=Get-Content -LiteralPath (Join-Path $OutputDir ('guard-response-'+$n+'.json')) -Raw|ConvertFrom-Json
 Need ($j.state -ceq 'OBSERVING' -and $j.window_complete -eq $false -and $j.stage -ceq 'before-gate' -and $j.nonce -ceq $n -and $script:mockPolls -eq 1) 'early nonce not real current proof'
 Need (!(Guard-Requests 'OBSERVING')) 'same nonce was processed twice'
 $bad=Make-Request 'after-core';Expect-Reject {Guard-Requests 'OBSERVING'} 'GUARD_STAGE_OR_NONCE_MISMATCH'
 Remove-Item -LiteralPath (Join-Path $OutputDir ('guard-request-'+$bad+'.json'))
 $a=Make-Request 'after-gate';$b=Make-Request 'after-core';Expect-Reject {Guard-Requests 'OBSERVING'} 'CONCURRENT_GUARD_REQUESTS'
 Remove-Item -LiteralPath (Join-Path $OutputDir ('guard-request-'+$b+'.json'))
 Need (Guard-Requests 'OBSERVING') 'second early stage rejected'
 Expect-Reject {Guard-Requests 'READY'} 'GUARD_WINDOW_STATE_MISMATCH'
 Write-Atomic 'guard-complete.json' @{completed=$true};Expect-Reject {Guard-Requests 'OBSERVING'} 'PREMATURE_GUARD_COMPLETE'
 Remove-Item -LiteralPath (Join-Path $OutputDir 'guard-complete.json')
 # Test-only emulation of the production's actual 420s/sample gate.
 $script:windowComplete=$true
 foreach($stage in @('after-core','after-decoder','after-native')){
  $n=Make-Request $stage;Need (Guard-Requests 'READY') 'late stage rejected'
  $j=Get-Content -LiteralPath (Join-Path $OutputDir ('guard-response-'+$n+'.json')) -Raw|ConvertFrom-Json
  Need ($j.state -ceq 'READY' -and $j.window_complete -eq $true -and $j.nonce -ceq $n) 'late response mismatch'
 }
 Need ($script:mockPolls -eq 5 -and ($script:accepted -join ',') -ceq ($stages -join ',')) 'one full poll per stage'
 Write-Atomic 'guard-complete.json' @{completed=$true};Guard-Ready
 $j=Get-Content -LiteralPath (Join-Path $OutputDir 'guard-status.json') -Raw|ConvertFrom-Json
 Need ($j.state -ceq 'FINALIZING' -and $j.window_complete -eq $true -and $script:mockPolls -eq 6) 'true final full poll'
 Need (@(Get-ChildItem -LiteralPath $OutputDir -Filter 'atomic-*' -File).Count -eq 0) 'atomic leftovers'
 Write-Host 'PASS_CONCURRENT_GUARD_PROTOCOL_HOST_FIXTURE'
}finally{Remove-Item -LiteralPath $OutputDir -Recurse -Force}
