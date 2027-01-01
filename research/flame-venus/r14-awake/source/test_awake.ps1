param([string]$Kit,[string]$Work)
$ErrorActionPreference='Stop';Set-StrictMode -Version Latest
$run=$Work
$runner=Join-Path $Kit 'Test-R14-Venus-Awake.ps1'
foreach($f in @($runner)+(Get-ChildItem -Path (Join-Path $Kit 'R14Awake') -Filter '*.ps1').FullName){
 $tokens=$null;$errors=$null;[void][Management.Automation.Language.Parser]::ParseFile($f,[ref]$tokens,[ref]$errors)
 if($errors.Count){throw "parse $f : $errors"}
}
# Create functions by evaluating their *exact* source including param declarations.
function Get-Definitions($File,$Names){
 $t=$null;$e=$null;$ast=[Management.Automation.Language.Parser]::ParseFile($File,[ref]$t,[ref]$e)
 foreach($n in $Names){
  $r=@($ast.FindAll({param($q) $q -is [Management.Automation.Language.FunctionDefinitionAst] -and $q.Name -ceq $n},$true));if($r.Count -ne 1){throw "Missing function $n"}
  $r[0].Extent.Text
 }
}
$defs=Get-Definitions $runner @('Need','Suspend-Counters','Assert-AwakePM','Need-Awake','Scan-KernelText','Native-EndRows','Kernel-LastStamp')
. ([scriptblock]::Create(($defs -join [char]10)))
function ThrowsLike([scriptblock]$Body,[string]$Pattern){
 try{& $Body}catch{if($_.Exception.Message -like $Pattern){return};throw}
 throw "expected rejection: $Pattern"
}
$samplepath=Join-Path $Work 'pm-before.txt'
function S([string]$cmd,[string]$name,[int]$seconds){
 Need ($cmd -cnotmatch '"') 'unsafe literal double quote in Android shell expression'
 (Get-Content -LiteralPath $script:samplepath -Raw).Trim()
}
$b=Suspend-Counters 'actual-baseline';Assert-AwakePM $b $b
$samplepath=Join-Path $Work 'pm-after.txt';$after=Suspend-Counters 'actual-after'
ThrowsLike {Assert-AwakePM $b $after} 'New PM transition or failure*'
foreach($p in @('success','fail','failed_freeze','failed_suspend','failed_prepare','failed_resume','failed_suspend_late','failed_resume_noirq','failed_resume_early','failed_suspend_noirq','slpi_crash_count')){
 $changed=$b|ConvertTo-Json|ConvertFrom-Json;$changed.$p++;ThrowsLike {Assert-AwakePM $b $changed} 'New PM transition*'
}
$pmBaseline=$null;$w=[pscustomobject]@{code=0;state='Awake';changing='false';keyguard='UNRESTRICTED'}
function Read-WakeState($Label,$Want){return $script:w}
Need-Awake 'unlocked';$w.changing='UNKNOWN';ThrowsLike {Need-Awake 'unknown'} 'Keep screen awake*'
$w.changing='false';$w.keyguard='RESTRICTED';ThrowsLike {Need-Awake 'locked'} 'Keep screen awake*'
$start=1.0;$coreProofVerified=$false;$fallbackExempt=@();$lastKernelText=''
$line=Get-Content (Join-Path $work 'actual-error-line.txt') -Raw
$stamp=Kernel-LastStamp $line;Need ($stamp -gt 0) 'No real printk failure in provided log'
$start=$stamp;Scan-KernelText $line 'historical'
$start=$stamp-0.0001;ThrowsLike {Scan-KernelText $line 'new'} 'New serious kernel alert*'
$start=1;ThrowsLike {Scan-KernelText '[    3.12345] PM: suspend entry (s2idle)' 'active'} 'New serious kernel alert*'
$actual='[    5.10000] qcom-venus aa00000.video-codec: SM8150 decoder release outcome=END status=0'
Need (@(Native-EndRows ($actual+[char]10+$actual) 5).Count -eq 1) 'Duplicate END improperly counted'
Need (@(Native-EndRows $actual 6).Count -eq 0) 'Old END accepted'
$definitions=Get-Definitions (Join-Path $Kit 'R14Awake/SensorGuard.ps1') @('Guard-Requests')
. ([scriptblock]::Create(($definitions -join [char]10)))
$OutputDir=Join-Path $work 'guard-fixture';[void](New-Item $OutputDir -ItemType Directory)
$stages=@('before-gate','after-gate','after-core','after-decoder','before-native-open','after-native','before-local-c2-open','after-codec2');$doneNonces=@{};$accepted=@();$windowComplete=$false;$pausedTotalMs=0;$sleepPauseNonce=''
$polls=0
function Poll-Sensors($Full){Need $Full 'nonce must take a full sample';$script:polls++}
function Guard-Record($State){return [ordered]@{state=$State}}
function Guard-Status($State){}
function Write-Atomic($Name,$Value){$Value|ConvertTo-Json|Set-Content -LiteralPath (Join-Path $OutputDir $Name)}
function Stage($Name,[switch]$Reject){
 $id=[guid]::NewGuid().ToString('N')
 $req=Join-Path $OutputDir "guard-request-$id.json"
 @{stage=$Name;nonce=$id}|ConvertTo-Json|Set-Content $req
 if($Reject){ThrowsLike {Guard-Requests 'OBSERVING'} '*GUARD_STAGE_OR_NONCE_MISMATCH*';Remove-Item $req;return}
 $pre=$script:polls
 Need (Guard-Requests 'OBSERVING') 'missing actual response'
 Need ($pre+1 -eq $script:polls) 'no full poll for fresh request'
 $reply=Get-Content (Join-Path $OutputDir "guard-response-$id.json") -Raw|ConvertFrom-Json
 Need ($reply.stage -ceq $Name -and $reply.nonce -ceq $id) 'mismatch nonce'
}
Stage after-sleep-1 -Reject;Stage after-core -Reject
foreach($name in $stages){Stage $name}
Need (($accepted -join ',') -ceq ($stages -join ',') -and $polls -eq 8) 'stage plan incorrect'
$pauseFile=Join-Path $OutputDir 'guard-sleep-pause-fake.json';'{}'|Set-Content $pauseFile
ThrowsLike {Guard-Requests 'OBSERVING'} 'SLEEP_MARKER_INVALID_IN_AWAKE_MODE'
Write-Output 'PASS_HOST_ONLY_PS: five scripts parsed; exact R13 PM log/counters replay; strict awake state; historical vs new fault; real END filtering; eight original-nonce guard-stage protocol transitions incl after-codec2; injected out-of-order/sleep stages rejected.'
