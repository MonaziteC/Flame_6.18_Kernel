$ErrorActionPreference='Stop'
function Need([bool]$x,[string]$msg){if(!$x){throw $msg}}
$root='h3kit/Flame-R16C2'
. "$root/R16Awake/PublicProof-R16.ps1"
. "$root/R16Awake/SensorIntegration-R16.ps1"
$fake="Beginning of dump -- C2ComponentStore: android.componentStore.flame_venus.qualifier`nSupported components:`n"
[xml]$xml=Get-Content -Raw service3/vendor/media_codecs_flame_venus.xml.source-only
foreach($component in $xml.SelectNodes('//MediaCodec')){
 $kind=if($component.name.EndsWith('.decoder')){1}else{2}
 $fake+="name: $($component.name)`ndomain: 1`nkind: $kind`nrank: $($component.rank)`nmediaType: $($component.type)`naliases:`n"
}
$fake+="Active components:`nNONE`nEnd of dump -- C2ComponentStore: android.componentStore.flame_venus.qualifier"
Test-R15LiveStoreDump $fake
foreach($bad in @($fake.Replace('640x480','1280x720'),$fake.Replace('kind: 2','kind: 1'),$fake.Replace('NONE','x'))){
 $rejected=$false;try{Test-R15LiveStoreDump $bad}catch{$rejected=$true};Need $rejected 'bad traits'
}
$plan=New-R16SensorPlan 'SADEP' -MaskBound -Raw 0xb002 -Admitted 8194
Need ($plan.Stages.Count -eq 14) 'stage count'
$m=Get-Content -Raw "$root/candidate-lock.json"|ConvertFrom-Json
$state=@{Process=@{Pid="1783";Ticks="8232";Token='1783:8232'}}
$sg=@{ActualMask=@{Raw=0xb002}}
function Same-Boot {}
function Assert-R15PublicService($State,[switch]$RequireReady){}
function Get-R16PhysicalNode{'/dev/video17'}
function Step($s){Write-Host $s}
$props=@{enable='0';driver='pending';decision='pending';proof_sha256='pending'}
function S($command,$label){
 switch -Wildcard ($label){
 'c2-encoder-label'{return 'crw-rw---- 1 system camera u:object_r:video_device:s0  81,  42 2027-01-02 19:24 /dev/video17'}
 'c2-live-driver'{return '/sys/bus/platform/drivers/qcom-venus'}
 'c2-encoder-dev'{return '81:42'}
 'c2-owner-pid'{return '1783'}
 'c2-owner-start'{return '8232'}
 'c2-admission'{return 'valid=1 raw=0xb002 admitted=0x2002 optin=1 ready=1'}
 'c2-context-*'{return 'u:object_r:vendor_default_prop:s0'}
 'c2-write-*'{$props[$label.Substring(9)]=$command.Split(' ')[-1];return}
 default{return $props[$label.Split('-')[-1]]}
 }
}
Enable-FlameC2Encoder $state /dev/video17
Need ($props.enable -ceq '1' -and $props.decision -ceq 'ready:video17:42:1783:8232') 'routing'
