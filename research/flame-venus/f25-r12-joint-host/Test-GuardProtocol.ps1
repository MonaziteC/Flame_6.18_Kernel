#requires -Version 5.1
# Pure host-only test: AST extracts actual guard functions, mocks sensor poll
# and live recorder. No ADB, no device and no claimed successful sleep.
$ErrorActionPreference='Stop';Set-StrictMode -Version Latest
$source=Join-Path $PSScriptRoot 'SensorGuard.ps1';$tok=$null;$errs=$null
$ast=[System.Management.Automation.Language.Parser]::ParseFile($source,[ref]$tok,[ref]$errs)
if($errs.Count){throw 'Guard source parse'}
foreach($name in @('Need','Write-Atomic','Guard-Record','Guard-Status','Guard-SleepPause','Guard-Requests')){
 $nodes=$ast.FindAll({param($n) $n -is [System.Management.Automation.Language.FunctionDefinitionAst] -and $n.Name -ceq $name},$true)
 if($nodes.Count -ne 1){throw "Missing actual function $name"};Invoke-Expression $nodes[0].Extent.Text
}
$OutputDir=Join-Path ([IO.Path]::GetTempPath()) ('flame-r12-protocol-test-'+[guid]::NewGuid().ToString('N'));[void](New-Item -ItemType Directory -Path $OutputDir)
$KernelRelease='synthetic-test-only';$base=@{boot='synthetic';uid='0';slot='_b';procs=@{system_server=@{pid='123';start_ticks=100};hal=@{pid='456';start_ticks=200}}};$baselineTable=@{sha256='test-only'}
$stages=@('after-sleep-1','after-sleep-2','before-gate','after-gate','after-core','after-decoder','after-native')
$script:accepted=@();$doneNonces=@{};$donePauseNonces=@{};$script:windowComplete=$false;$script:sleepPauseNonce='';$script:pausedTotalMs=0L;$script:mockPolls=0;$script:resumeFor=$null;$clock=[Diagnostics.Stopwatch]::StartNew()
function Poll-Sensors([bool]$Full){Need $Full 'Each stage real full poll (mock boundary here)';$script:mockPolls++;return @{uptime=500}}
function Check-Live {
 # Test-only simulated host resume after the real core function has already
 # published its PAUSED response. No sensor poll inside this waiting callback.
 if($null -ne $script:resumeFor){$v=$script:resumeFor
  if((Test-Path -LiteralPath (Join-Path $OutputDir ('guard-sleep-paused-'+$v.nonce+'.json')))-and !(Test-Path -LiteralPath (Join-Path $OutputDir ('guard-sleep-resume-'+$v.nonce+'.json')))){
   Need ($script:sleepPauseNonce -ceq $v.nonce) 'Pause state not armed'
   Write-Atomic ('guard-sleep-resume-'+$v.nonce+'.json') @{nonce=$v.nonce;stage=$v.stage}
  }
 }
}
function Make-Request([string]$Stage){$nonce=[guid]::NewGuid().ToString('N');Write-Atomic ('guard-request-'+$nonce+'.json') @{nonce=$nonce;stage=$Stage};return $nonce}
function Expect-Reject([scriptblock]$Action,[string]$Reason){$failed=$false;try{& $Action|Out-Null}catch{if($_.Exception.Message -match [regex]::Escape($Reason)){$failed=$true}else{throw}};Need $failed "Expected $Reason"}
try{
 $n=Make-Request 'after-sleep-1';Expect-Reject {Guard-Requests 'OBSERVING'} 'SLEEP_PAUSE_REQUIRED_BEFORE_HARDWARE_STAGES';Remove-Item -LiteralPath (Join-Path $OutputDir ('guard-request-'+$n+'.json')) -Force
 for($i=1;$i -le 2;$i++){
  $n=[guid]::NewGuid().ToString('N');$st='after-sleep-'+$i;$script:resumeFor=@{nonce=$n;stage=$st}
  Write-Atomic ('guard-sleep-pause-'+$n+'.json') $script:resumeFor
  $p=Guard-SleepPause;Need ($null -ne $p -and $script:accepted.Count -eq $i -and $script:accepted[-1] -ceq $st) 'Actual resume stage not accepted'
  $ack=Get-Content -LiteralPath (Join-Path $OutputDir ('guard-sleep-paused-'+$n+'.json')) -Raw|ConvertFrom-Json
  $end=Get-Content -LiteralPath (Join-Path $OutputDir ('guard-sleep-resume-response-'+$n+'.json')) -Raw|ConvertFrom-Json
  Need ($ack.state -ceq 'PAUSED' -and $ack.window_complete -eq $false -and $ack.sleep_pause_nonce -ceq $n -and $end.state -ceq 'OBSERVING' -and $end.sleep_pause_nonce -ceq '') 'Pause state incorrectly authorizes a hardware stage'
  Need ($script:mockPolls -eq ($i*2)) 'Non-pause or missing fresh full poll'
 }
 $script:resumeFor=$null
 Need ($null -eq (Guard-SleepPause)) 'Duplicate pause accepted'
 $n=Make-Request 'before-gate';Need (Guard-Requests 'OBSERVING') 'baseline after two actual wakes'
 $n=Make-Request 'after-gate';Need (Guard-Requests 'OBSERVING') 'after gate'
 Expect-Reject {Guard-Requests 'READY'} 'GUARD_WINDOW_STATE_MISMATCH'
 $script:windowComplete=$true
 foreach($stage in @('after-core','after-decoder','after-native')){$n=Make-Request $stage;Need (Guard-Requests 'READY') 'late real stage'}
 Need ($script:mockPolls -eq 9 -and ($script:accepted -join ',') -ceq ($stages -join ',')) 'Expected 7 stages, 9 actual full mock polls'
 Write-Host 'PASS_HOST_ONLY_PASSIVE_SLEEP_PROTOCOL (not hardware)'
} finally {if(Test-Path -LiteralPath $OutputDir){Remove-Item -LiteralPath $OutputDir -Recurse -Force}}
