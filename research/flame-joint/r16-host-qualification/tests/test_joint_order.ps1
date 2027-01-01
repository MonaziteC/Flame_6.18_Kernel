# Execute exact selected-stage body from reviewed script, all hardware/transport replaced
# with in-memory fixtures. No ADB, module load, flash, or intervention.
param([Parameter(Mandatory)][string]$Source)
$ErrorActionPreference='Stop';Set-StrictMode -Version Latest
function Need([bool]$Ok,[string]$Why){if(!$Ok){throw $Why}}
$all=[IO.File]::ReadAllText($Source)
$a=$all.IndexOf(" `$initialStability='PASS_420S_ACTUAL_AWAKE_WINDOW'")
$b=$all.IndexOf("`n}catch{`n Step (`"STOP at `"+`$stage", $a)
Need ($a -gt 0 -and $b -gt $a) 'Exact stage body boundary'
$body=[scriptblock]::Create($all.Substring($a,$b-$a))
Add-Type 'using System.IO; namespace FlameR13JointHost { public class Job { public static string ReadText(string p){return File.ReadAllText(p);} } }'
function Ev([string]$Name){[void]$script:events.Add($Name)}
function Step([string]$s){}
function Healthy{};function No-Early{};function Need-Awake([string]$x){};function Check-Alerts([string]$x){};function Same-Boot{};function Assert-PublicInert{}
function Assert-LoadedModules([string[]]$Late=@()){}
function Check-Hash($p,$s){}
function Request-R16SensorStage($g,[string]$Stage){Ev ("stage:"+$Stage);if($Stage -ceq 'after-core' -and $NativeEncoder){$g.ActualMask=[pscustomobject]@{Raw=$script:mask;Admitted=$script:mask}}}
function Run-R16Airbrush {Ev 'airbrush';if($script:failA){throw 'synthetic Airbrush refusal'};return 'pmic-revision-observed 0x42 and cold-restored'}
function Get-R16PassiveStatus {Ev 'hidl';[pscustomobject]@{Token='1234:5678'}}
function Initialize-R15Public {Ev 'public-inert-preflight';[pscustomobject]@{Process=[pscustomobject]@{Token='1234:5678'}}}
function Assert-R15PublicService($State,[switch]$RequireReady){}
function S([string]$Cmd,[string]$Name,[int]$Seconds=8){
 switch -Wildcard ($Cmd){
  'cat */flame_status' {'HFI_READY_UNVERIFIED_FRAME profile=456';break}
  'readlink -f */driver' {'/sys/bus/platform/drivers/qcom-venus';break}
  'cat */parameters/flame_sm8150_decode' {'Y';break}
  'cat */parameters/flame_sm8150_qtbl' {'456';break}
  'cat */parameters/flame_sm8150_encode' {if($NativeEncoder){'Y'}else{'N'};break}
  'cat */parameters/flame_android_c2' {if($PublicDecoder){'Y'}else{'N'};break}
  'cat */parameters/flame_native_encode' {'Y';break}
  'cat */flame_encoder_fw' {'actual-mask';break}
  'dmesg' {'[ 100.000000] benign';break}
  'chmod *' {'';break}
  default {throw "Unexpected mocked shell: $Cmd"}
 }
}
function A([string[]]$Argv,[string]$Name,[int]$Seconds=8,[switch]$Optional){
 if($Name -cmatch '^insmod-'){Ev $Name}
 if($Name -ceq 'insmod-gate-once'){return [pscustomobject]@{Code=0;DrainComplete=$true;Text="R16_GATE_REMOTE_CLAIMED`nR16_GATE_INSMOD_RETURNED"}}
 [pscustomobject]@{Code=0;DrainComplete=$true;Text=''}
}
function Build-GateDispatchCommand($b,$p,$s,$r,$d,$h){'fake-gate-command'}
function Claim-HostAttempt($p){Ev 'host-marker'}
function Gate-DispatchOutcome($r){if($r.Text -match 'R16_GATE_INSMOD_RETURNED'){'INSMOD_RETURNED_UNVERIFIED'}else{'UNKNOWN'}}
function Gate-Ready([bool]$Unbound){}
function Kernel-LastStamp([string]$t){[double]100}
function Build-R16ModuleCommand($w,$sha,$en,$pub){"fake-$w"}
function Verify-CoreProof{}
function Get-R16PhysicalNode([string]$Kind){if($Kind -ceq 'decoder'){'/dev/video16'}else{'/dev/video17'}}
function Invoke-R16NativeDecoder($Probe,$Fixture,$Remote,$Node,$Public){
 Ev 'native-decoder';Request-R16SensorStage $sg 'before-native-decoder';Request-R16SensorStage $sg 'after-native-decoder'
 [pscustomobject]@{status='PASS_NATIVE_R16_AVC_24';actual_end_count=1;anchor=100.0}
}
function Get-R16EncoderMask([string]$t){[pscustomobject]@{Raw=$script:mask;Admitted=$script:mask}}
function Invoke-R16NativeEncode($ProbePath,$ProbeSHA,$RemoteStage,$ExpectedBoot,$ExpectedNode,$ExpectedSystemPid,$ExpectedSystemStart,[scriptblock]$RequestFreshSensorStage){
 Ev 'native-encoder'
 $res=@()
 foreach($kind in @('avc','hevc')){
  $bit=if($kind -ceq 'avc'){2}else{8192}
  if($script:mask -band $bit){
   foreach($size in @('640x480','1280x720')){
    & $RequestFreshSensorStage "before-encoder-$kind-$size"; & $RequestFreshSensorStage "after-encoder-$kind-$size";$res+=@([pscustomobject]@{anchor=101.0})
   }
  }
 }
 [pscustomobject]@{status='COLLECTED_NATIVE_EVIDENCE_NOT_PUBLIC_C2';results=$res}
}
function Invoke-R15Public($State,$Node){Ev 'public-app';Request-R16SensorStage $sg 'after-public-enable';Request-R16SensorStage $sg 'before-public-app';[pscustomobject]@{anchor=102.0;end_count=1}}
function Complete-R16SensorGuard($G){Ev 'final-guard'}
function Scan-KernelText($t,$l){}
function Native-EndRows([string]$Text,[double]$Anchor){if($PublicDecoder -and $Anchor -lt 102.0){'native END';'public END'}else{'END'}}
function Get-R16KernelRows([string]$Text,[double]$After){$n=0;if($script:mask -band 2){$n+=2};if($script:mask -band 8192){$n+=2};for($i=0;$i -lt $n;$i++){[pscustomobject]@{Message='qcom-venus aa00000.video-codec: SM8150 encoder release outcome=END status=0'}}}
function Save-Summary($Status,$Reason){Ev 'summary'}
function Scenario([string]$Flags,[long]$Mask,[bool]$FailA,[bool]$ExpectStop){
 $script:events=[Collections.Generic.List[string]]::new();$script:mask=$Mask;$script:failA=$FailA
 $Airbrush=$Flags.Contains('A');$NativeEncoder=$Flags.Contains('E');$PublicDecoder=$Flags.Contains('P');$wantD=$Flags.Contains('D')
 $root=$script:tmp;$run=$script:tmp;$lastKernelText='';$stage='';$boot='00000000-1111-4222-8333-444444444444';$systemPid='1234';$systemStart=5678L;$remote="/data/local/tmp/flame-venus-r16-$boot";$stageRemote='';$marker=Join-Path $run 'fake-marker';$publicState=$null;$publicResult=$null;$encoderResult=$null;$nativeResult=$null;$start=0.0
 $sg=[pscustomobject]@{ActualMask=$null}
 $h=[pscustomobject]@{Alive=$true};$h|Add-Member ScriptMethod End {param($a,$b) [pscustomobject]@{NaturalExit=$false;DrainComplete=$true;Exited=$true}}
 $live=[pscustomobject]@{Out=(Join-Path $run 'empty-log');Host=$h}
 $m=[pscustomobject]@{files=[pscustomobject]@{'modules/flame_venus_gate.ko'='a'*64;'modules/venus-core.ko'='b'*64;'modules/venus-dec.ko'='c'*64;'modules/venus-enc.ko'='d'*64;'Venus/flame_native_encode_probe'='e'*64}}
 $enc=$null;$caught=$null
 try{& $body}catch{$caught=$_.Exception.Message}
 if($ExpectStop){Need ($caught -ceq 'synthetic Airbrush refusal' -and ($script:events -join ',') -ceq 'airbrush') "Airbrush refusal unsafe or wrong cause: $caught $($script:events -join ',')"}
 else{
  Need ($null -eq $caught) "Unexpected scenario $Flags/$Mask STOP: $caught"
  $ev=@($script:events.ToArray());Need ($ev[-1] -ceq 'summary') 'Final evidence missing'
  if(!$wantD){Need (@($ev|Where-Object{$_ -match 'insmod|native-|public-app|hidl'}).Count -eq 0) 'Stability/Airbrush mode touched Venus'}
  if($wantD){Need ($ev.IndexOf('native-decoder') -gt $ev.IndexOf('insmod-decoder-once') -and $ev.IndexOf('host-marker') -lt $ev.IndexOf('insmod-gate-once')) 'Native decoder/marker order wrong'}
  if($Airbrush -and $wantD){Need ($ev.IndexOf('airbrush') -lt $ev.IndexOf('insmod-gate-once') -and $ev.IndexOf('airbrush') -lt $ev.IndexOf('hidl')) 'Airbrush not first'}
  if($NativeEncoder -and $Mask -gt 0){Need ($ev.IndexOf('native-encoder') -gt $ev.IndexOf('native-decoder') -and $ev.IndexOf('insmod-encoder-once') -gt $ev.IndexOf('native-decoder')) 'Encoder precedes actual decoder'}
  if($NativeEncoder -and $Mask -eq 0){Need ($ev -cnotcontains 'native-encoder' -and $ev -cnotcontains 'insmod-encoder-once') 'Mask-zero encoded'}
  if($PublicDecoder){Need ($ev.IndexOf('public-app') -gt $ev.IndexOf('native-decoder') -and (!$NativeEncoder -or $Mask -eq 0 -or $ev.IndexOf('public-app') -gt $ev.IndexOf('native-encoder'))) 'Public activation before native'}
 }
 "PASS exact selected-stage fixture $Flags mask=$Mask expected_stop=$ExpectStop"
}
$script:tmp=Join-Path ([IO.Path]::GetTempPath()) ('r16-stage-mock-'+[guid]::NewGuid().ToString('N'));[void](New-Item -ItemType Directory -Path $script:tmp)
try{
 [IO.File]::WriteAllText((Join-Path $script:tmp 'empty-log'),'')
 Scenario 'S' 0 $false $false
 Scenario 'SA' 0 $false $false
 Scenario 'SAD' 0 $true $true
 Scenario 'SAD' 0 $false $false
 Scenario 'SDE' 0 $false $false
 Scenario 'SDEP' 2 $false $false
 Scenario 'SADEP' 8194 $false $false
}finally{Remove-Item -LiteralPath $script:tmp -Recurse -Force}
