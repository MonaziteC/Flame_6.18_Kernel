param([Parameter(Mandatory)][string]$Source,[string]$ActualGateReplay)
$ErrorActionPreference='Stop';Set-StrictMode -Version Latest
function Need([bool]$Ok,[string]$Why){if(!$Ok){throw $Why}}
$t=$null;$e=$null;$ast=[System.Management.Automation.Language.Parser]::ParseFile($Source,[ref]$t,[ref]$e);Need (@($e).Count -eq 0) 'AST failed'
foreach($n in @('Get-R16KernelRows','Native-EndRows','Gate-Ready','Build-GateDispatchCommand','Gate-DispatchOutcome','Build-R16ModuleCommand','Assert-LoadedModules','Scan-KernelText')){
 $a=@($ast.FindAll({param($x) $x -is [System.Management.Automation.Language.FunctionDefinitionAst] -and $x.Name -ceq $n},$true));Need ($a.Count -eq 1) "function count $n";. ([scriptblock]::Create($a[0].Extent.Text))
}
function Fail([scriptblock]$S,[string]$Why){$f=$false;try{& $S}catch{$f=$true};Need $f $Why}
Add-Type 'using System.IO; namespace FlameR13JointHost { public class Job { public static string ReadText(string p){return File.ReadAllText(p);} } }'
$d=Join-Path ([IO.Path]::GetTempPath()) ('r16-kernel-proof-'+[guid]::NewGuid().ToString('N'))
[void](New-Item -ItemType Directory -Path $d)
try{
 $run=$d;$start=100.0;$actual=Join-Path $d 'live.txt';$coreProofVerified=$false;$fallbackExempt=@()
 $gateRows="[  101.012345] flame-venus-gate: NS fwspec=0x00602300 aperture=0x0..0xffffffffffff`n[  101.045678] flame-venus-gate: GREADY: unbound NS device, exact reserved IOVA ranges, strict DMA group"
 if($ActualGateReplay){$gateRows=[IO.File]::ReadAllText($ActualGateReplay);$start=0.0}
 [IO.File]::WriteAllText($actual,$gateRows)
 $live=[pscustomobject]@{Host=[pscustomobject]@{Alive=$true};Out=$actual}
 $script:snapshot='[ 999.000000] benign newer ring row';$script:moduleRows='ftm5 100 0 - Live 0x00000000'
 function Healthy{}
 function S([string]$Cmd,[string]$Name,[int]$Seconds=8){
  switch -Wildcard ($Cmd){
   'tr -d *status' {'okay';break}
   'cat /sys/module/flame_venus_gate/parameters/enumerate' {'Y';break}
   'cat /sys/module/flame_venus_gate/parameters/result' {'GREADY';break}
   'dmesg' {$script:snapshot;break}
   'readlink -f /sys/bus/platform/devices/aa00000.video-codec/iommu_group' {'/sys/kernel/iommu_groups/29';break}
   'cat /sys/kernel/iommu_groups/29/type' {'DMA';break}
   'ls -1 /sys/kernel/iommu_groups/29/devices' {'aa00000.video-codec';break}
   'cat /sys/kernel/iommu_groups/29/reserved_regions' {"0x00000000 0x257fffff reserved`n0xe0000000 0xffffffff reserved";break}
   'cat /proc/modules' {$script:moduleRows;break}
   default{throw "unexpected mocked S: $Cmd"}
  }
 }
 function A([string[]]$Argv,[string]$Name,[int]$Seconds=8,[switch]$Optional){[pscustomobject]@{Code=0;DrainComplete=$true;Text=''}}
 Gate-Ready $true
 $script:snapshot=$gateRows -replace '(?m)^\[\s*','<6>['
 Gate-Ready $false
 $script:snapshot=$gateRows+"`n[ 999.100000] flame-venus-gate: GREADY: duplicate actual attempt"
 Fail {Gate-Ready $false} 'Distinct GREADY duplicate accepted'
 $script:snapshot='[ 999.100000] flame-venus-gate: GFAIL_STOP deliberate test';Fail {Gate-Ready $false} 'GFAIL accepted'
 $script:snapshot='[ 999.000000] benign';[IO.File]::WriteAllText($actual,($gateRows -replace '0x00602300','0x00602301'));Fail{Gate-Ready $false} 'Wrong fwspec accepted'
 [IO.File]::WriteAllText($actual,$gateRows)
 $end='qcom-venus aa00000.video-codec: SM8150 decoder release outcome=END status=0'
 $k="[ 101.000000] $end`n<6>[101.0] $end`n[ 102.000000] $end`n[ 103.000000] qcom-venus aa00000.video-codec: SM8150 encoder release outcome=END status=0"
 Need (@(Native-EndRows $k 100.0).Count -eq 2 -and @(Native-EndRows $k 101.0).Count -eq 1 -and @(Native-EndRows $k 102.0).Count -eq 0) 'Strict distinct later actual decoder END mismatch'
 Need (@(Get-R16KernelRows $k 100).Count -eq 3) 'Canonical live/snapshot dedup failure'
 $boot='00000000-1111-4222-8333-444444444444';$systemPid='1234';$systemStart=5678L;$stageRemote="/data/local/tmp/flame-venus-r16-stage-$boot-"+('a'*32);$remote="/data/local/tmp/flame-venus-r16-$boot";$sha='b'*64
 $c=Build-GateDispatchCommand $boot $systemPid $systemStart $remote $stageRemote $sha
 foreach($q in @('flame-venus-r16','ro.hardware','/sys/kernel/notes','public.enable','public.decision','R16_GATE_REMOTE_CLAIMED','stat -c %u:%a')){Need ($c.Contains($q)) "gate command missing $q"}
 Need ($c.IndexOf("mkdir $remote") -lt $c.IndexOf('insmod')) 'Atomic marker after physical operation'
 $path=Join-Path $d 'gate.sh';[IO.File]::WriteAllText($path,$c);& /bin/sh -n $path;Need ($LASTEXITCODE -eq 0) 'gate shell syntax'
 foreach($which in @('core','decoder','encoder')){
  $c=Build-R16ModuleCommand $which $sha $true $true
  foreach($q in @('ro.hardware','/sys/kernel/notes','public.enable','public.decision','GREADY','stat -c %u:%a')){Need ($c.Contains($q)) "late module command missing $q"}
  [IO.File]::WriteAllText($path,$c);& /bin/sh -n $path;Need ($LASTEXITCODE -eq 0) 'late module shell syntax'
 }
 Need ((Gate-DispatchOutcome ([pscustomobject]@{Code=0;DrainComplete=$true;Text="R16_GATE_REMOTE_CLAIMED`nR16_GATE_INSMOD_RETURNED"})) -ceq 'INSMOD_RETURNED_UNVERIFIED') 'Gate receipt parse'
 Need ((Gate-DispatchOutcome ([pscustomobject]@{Code=0;DrainComplete=$false;Text="R16_GATE_REMOTE_CLAIMED`nR16_GATE_INSMOD_RETURNED"})) -ceq 'REQUESTED_UNKNOWN') 'Uncertain gate receipt accepted'
 Assert-LoadedModules
 $script:moduleRows+="`nold_stock_driver 99 0 - Live 0x00000000";Fail {Assert-LoadedModules} 'Legacy module admitted'
 $script:moduleRows='venus_dec 100 0 - Live 0x00000000';Fail {Assert-LoadedModules} 'Late module admitted without reviewed list'
 $script:moduleRows='venus_core 100 0 - Live 0x00000000';Fail {Assert-LoadedModules @('venus_core','venus_dec')} 'Missing required late module accepted'
 'PASS: actual Gate-Ready source with ring-pruned and duplicate snapshots, GFAIL and fwspec rejection; strict decoder END boundary; actual gate/core/dec/enc shell syntax and marker/late module inventory negative cases'
}finally{Remove-Item -LiteralPath $d -Recurse -Force}
