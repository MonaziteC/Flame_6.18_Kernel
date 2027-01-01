# Offline synthetic fixtures against actual generated functions. No ADB or phone.
param([Parameter(Mandatory)][string]$Root)
$ErrorActionPreference='Stop';Set-StrictMode -Version Latest
function Need([bool]$Ok,[string]$Why){if(!$Ok){throw $Why}}
function Sensor-Need([bool]$Ok,[string]$Why){Need $Ok $Why}
function Load-ExactFunctions([string]$Path,[string[]]$Names){
 $t=$null;$e=$null;$ast=[System.Management.Automation.Language.Parser]::ParseFile($Path,[ref]$t,[ref]$e);Need (@($e).Count -eq 0) 'AST failed'
 foreach($n in $Names){$a=@($ast.FindAll({param($x) $x -is [System.Management.Automation.Language.FunctionDefinitionAst] -and $x.Name -ceq $n},$true));Need ($a.Count -eq 1) "function count $n";. ([scriptblock]::Create($a[0].Extent.Text));Set-Item -LiteralPath ('Function:script:'+$n) (Get-Item -LiteralPath ('Function:'+$n)).ScriptBlock}
}
function Assert-Fails([scriptblock]$S,[string]$Why){$bad=$false;try{& $S}catch{$bad=$true};Need $bad $Why}
$names=@('Get-R16EncoderMask','New-R16SensorPlan','Test-R16PlanPrefix')
foreach($file in @('SensorGuard-R16.ps1','SensorIntegration-R16.ps1')){
 Load-ExactFunctions (Join-Path $Root $file) $names
 $p=New-R16SensorPlan 'S';Need ($p.Bound -and $p.Stages.Count -eq 0) 'stability-only stages'
 $p=New-R16SensorPlan 'SA';Need ($p.Bound -and ($p.Stages -join ',') -ceq 'before-airbrush,after-airbrush') 'Airbrush-only'
 $p=New-R16SensorPlan 'SADEP';Need (!$p.Bound -and ($p.Stages -join ',') -ceq 'before-airbrush,after-airbrush,before-gate,after-gate,after-core') 'unknown encoder fixed prefix'
 $m=Get-R16EncoderMask 'valid=1 raw=0x2006 admitted=0x2002 optin=1 ready=1';$p=New-R16SensorPlan 'SADEP' -MaskBound -Raw $m.Raw -Admitted $m.Admitted
 Need ($p.Stages.Count -eq 22 -and $p.Stages[5] -ceq 'after-decoder' -and $p.Stages[8] -ceq 'before-encoder-load' -and $p.Stages[17] -ceq 'after-encoder-hevc-1280x720' -and $p.Stages[-1] -ceq 'after-public-app') 'all tuple stages/order'
 $p=New-R16SensorPlan 'SDE' -MaskBound -Raw 2 -Admitted 2;Need ($p.Stages.Count -eq 12 -and $p.Stages[-1] -ceq 'after-encoder-avc-1280x720') 'AVC-only'
 $p=New-R16SensorPlan 'SDE' -MaskBound -Raw 8192 -Admitted 8192;Need ($p.Stages.Count -eq 12 -and $p.Stages[-1] -ceq 'after-encoder-hevc-1280x720') 'HEVC-only'
 $p=New-R16SensorPlan 'SDEP' -MaskBound -Raw 4 -Admitted 0;Need ($p.Stages.Count -eq 10 -and ($p.Stages -join ',') -cnotmatch 'encoder-load|encoder-avc|encoder-hevc') 'zero admitted encoder'
 Assert-Fails {New-R16SensorPlan 'SE'} 'encoder without decoder accepted'
 Assert-Fails {New-R16SensorPlan 'SP'} 'public without decoder accepted'
 Assert-Fails {New-R16SensorPlan 'SD' -MaskBound -Raw 2 -Admitted 2} 'unexpected mask accepted'
 Assert-Fails {New-R16SensorPlan 'SDE' -MaskBound -Raw 2 -Admitted 8192} 'wrong mask accepted'
 Assert-Fails {Get-R16EncoderMask 'valid=1 raw=0x2 admitted=0x2002 optin=1 ready=1'} 'inconsistent actual mask'
 Assert-Fails {Get-R16EncoderMask 'valid=0 raw=0x2 admitted=0x2 optin=1 ready=1'} 'invalid firmware accepted'
 Need (Test-R16PlanPrefix @('a') @('a','b')) 'expected prefix rejected';Need (!(Test-R16PlanPrefix @('b') @('a','b'))) 'wrong prefix accepted'
 Write-Host "PASS actual pure stage functions $file"
}
# Real guard request function with only transport, poll, files and status mocked.
Load-ExactFunctions (Join-Path $Root 'SensorGuard-R16.ps1') (@('Guard-Requests')+$names)
$script:tmp=Join-Path ([IO.Path]::GetTempPath()) ('r16-sensor-mock-'+[guid]::NewGuid().ToString('N'));[void](New-Item -ItemType Directory -Path $script:tmp)
function Poll-Sensors([bool]$Full){Need $Full 'stage snapshot not full';$script:polls++}
function Get-Shell([string]$C,[string]$L,[int]$Cap,[int]$Ms){Need ($C -ceq 'cat /sys/bus/platform/devices/aa00000.video-codec/flame_encoder_fw') 'unexpected device command';$script:maskReads++;return 'valid=1 raw=0x2002 admitted=0x2002 optin=1 ready=1'}
function Guard-Record([string]$State){return [ordered]@{state=$State;accepted_stages=@($script:accepted);plan_bound=$script:plan.Bound}}
function Write-Atomic([string]$Name,$O){$O|ConvertTo-Json -Depth 5|Set-Content -LiteralPath (Join-Path $script:OutputDir $Name) -Encoding UTF8}
function Guard-Status([string]$State){}
function Reset-Case([string]$Mode){$script:OutputDir=Join-Path $script:tmp ([guid]::NewGuid().ToString('N'));[void](New-Item -ItemType Directory -Path $script:OutputDir);$script:PlanMode=$Mode;$script:plan=New-R16SensorPlan $Mode;$script:stages=@($script:plan.Stages);$script:accepted=@();$script:doneNonces=@{};$script:windowComplete=$true;$script:pausedTotalMs=0L;$script:sleepPauseNonce='';$script:polls=0;$script:maskReads=0}
function Send-Stage([string]$Stage){$nonce=[guid]::NewGuid().ToString('N');$j=@{nonce=$nonce;stage=$Stage};$j|ConvertTo-Json|Set-Content -LiteralPath (Join-Path $script:OutputDir "guard-request-$nonce.json") -Encoding UTF8;return $nonce}
try{
 Reset-Case 'SADEP';$script:windowComplete=$false;$n=Send-Stage 'before-airbrush';Assert-Fails {Guard-Requests 'OBSERVING'} 'physical accepted before stability';Need ($script:polls -eq 0 -and $script:accepted.Count -eq 0) 'early physical request side effect'
 Reset-Case 'SADEP';$n=Send-Stage 'after-airbrush';Assert-Fails {Guard-Requests 'READY'} 'out-of-order accepted';Need ($script:polls -eq 0) 'out of order poll'
 Reset-Case 'SADEP';$seq=@('before-airbrush','after-airbrush','before-gate','after-gate','after-core')
 foreach($stage in $seq){$n=Send-Stage $stage;Need (Guard-Requests 'READY') 'stage not accepted';Need (!(Guard-Requests 'READY')) 'same nonce repeated'}
 Need ($script:maskReads -eq 1 -and $script:plan.Bound -and $script:stages.Count -eq 22) 'actual after-core plan did not bind once'
 foreach($stage in @($script:stages[5..21])){$n=Send-Stage $stage;Need (Guard-Requests 'READY') 'dynamic stage not accepted'}
 Need ($script:accepted.Count -eq 22 -and $script:polls -eq 22 -and $script:maskReads -eq 1) 'all 22 real snapshot stages incorrect'
 $n=Send-Stage 'after-public-app';Assert-Fails {Guard-Requests 'READY'} 'extra request accepted'
 Write-Host 'PASS actual guard nonce/order/READY/one-time mask binding/full dynamic sequence fixtures'
}finally{Remove-Item -LiteralPath $script:tmp -Recurse -Force}
# Parent actual plan validation refuses independent mask drift.
Load-ExactFunctions (Join-Path $Root 'SensorIntegration-R16.ps1') (@('Assert-R16GuardPlan')+$names)
$G=[pscustomobject]@{PlanMode='SDE';ActualMask=[pscustomobject]@{Raw=2;Admitted=2}};$p=New-R16SensorPlan 'SDE' -MaskBound -Raw 2 -Admitted 2
$o=[pscustomobject]@{plan_mode='SDE';plan_bound=$true;encoder_mask_bound=$true;encoder_raw=2;encoder_admitted=2;planned_stages=$p.Stages;accepted_stages=@('before-gate','after-gate','after-core')}
[void](Assert-R16GuardPlan $G $o);$o.encoder_raw=8192;$o.encoder_admitted=8192;$o.planned_stages=(New-R16SensorPlan 'SDE' -MaskBound -Raw 8192 -Admitted 8192).Stages;Assert-Fails {Assert-R16GuardPlan $G $o} 'parent independent mask drift accepted'
Write-Host 'PASS parent independent mask/plan guard'
