#requires -Version 5.1
# Host-only fixture: extract only the three pure proof functions, never execute
# the device-oriented script entry point or start ADB.
$ErrorActionPreference='Stop';Set-StrictMode -Version Latest
$tok=$null;$err=$null
$ast=[System.Management.Automation.Language.Parser]::ParseFile((Join-Path $PSScriptRoot 'Probe-Venus.ps1'),[ref]$tok,[ref]$err)
if(@($err).Count){throw 'Proof source syntax failure'}
foreach($name in @('Get-PrintkLast','Get-KernelReleaseProof','Get-NativeResult')){
 $f=@($ast.FindAll({param($a) $a -is [System.Management.Automation.Language.FunctionDefinitionAst] -and $a.Name -ceq $name},$true))
 if($f.Count -ne 1){throw 'Missing/duplicate proof function'}
 . ([scriptblock]::Create($f[0].Extent.Text))
}
function Need([bool]$Value,[string]$Why){if(!$Value){throw $Why}}
$p='qcom-venus aa00000.video-codec: SM8150 '
$good='[  101.100000] '+$p+'decoder release outcome=END status=0'
$old='[  90.000000] '+$p+'decoder release status=-5'
$base=($old+"`n"+$good+"`n"+$good)
Need ((Get-PrintkLast $base) -eq 101.1) 'printk anchor'
$r=Get-KernelReleaseProof $base 100.0
Need ($r.Observed -and $r.EndCount -eq 1 -and $r.AlertCount -eq 0) 'distinct END, stale failure ignored'
foreach($bad in @('decoder release status=-5','decoder release failed phase=STOP ret=-110 first=-110 state=4 sys_error=1','decoder release outcome=END status=-5','decoder release outcome=ABORT status=-5','decoder release outcome=PAS_STOPPED status=-5','decoder release outcome=QUARANTINED status=-5','actual PAS stop ret=0; DMA ownership revoked','HFI session wait failed pkt=0x123 arg=0x0 state=5 reply=0x5 timeout=1 ret=-110','retaining 4 MMAP buffers (1048576 bytes)','malformed sequence event subtype=0x1 size=32')){
 $r=Get-KernelReleaseProof ($base+"`n[  102.000000] "+$p+$bad) 100.0
 Need ($r.EndCount -eq 1 -and $r.AlertCount -eq 1) "unhandled release failure: $bad"
}
$r=Get-KernelReleaseProof ($base+"`n[  103.000000] "+$p+'decoder release outcome=END status=0') 100.0
Need ($r.EndCount -eq 2) 'distinct duplicate END must not pass'
$r=Get-KernelReleaseProof ($good+"`n[  105.000000] other current line") 104.0
Need ($r.Observed -and $r.EndCount -eq 0) 'stale END must not pass'
$r=Get-KernelReleaseProof ($base+"`n[  102.100000] arm-smmu: context fault") 100.0
Need ($r.AlertCount -eq 1) 'IOMMU fault must not pass'
$line='T+500ms RESULT status=PASS_HW_DECODE code=0 stage=complete submitted=24 consumed=24 frames=24 matched=24 ts_matches=24 source=1 stop=1 last=1 eos=1 cleaned=1'
$r=Get-NativeResult $line
Need ($r.frames -eq 24 -and $r.ts_matches -eq 24 -and $r.cleaned -eq 1) 'parse strict counters'
$r=Get-NativeResult ($line.Replace('status=PASS_HW_DECODE code=0','status=CLEANUP_FAILED code=9').Replace('cleaned=1','cleaned=0'))
Need ($r.status -ceq 'CLEANUP_FAILED' -and $r.frames -eq 24 -and $r.cleaned -eq 0) 'retain real frames on cleanup failure'
Need ($null -eq (Get-NativeResult ($line+"`n"+$line))) 'duplicate native RESULT must not pass'
Write-Host 'PASS_HOST_NATIVE_PROOF_FIXTURE (synthetic log only, no device)'
