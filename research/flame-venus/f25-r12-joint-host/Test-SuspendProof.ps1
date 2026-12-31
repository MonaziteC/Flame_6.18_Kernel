#requires -Version 5.1
# Pure host-only source test. No ADB or device. Mock captured lines and
# counters test parser only; a real phone still must prove successful sleep.
$ErrorActionPreference='Stop'
$src=Join-Path $PSScriptRoot 'Test-R12-Venus.ps1'
$tok=$null;$parseErr=$null;$ast=[System.Management.Automation.Language.Parser]::ParseFile($src,[ref]$tok,[ref]$parseErr)
if($parseErr.Count -ne 0){throw 'Outer source parse failed'}
foreach($name in @('Need','Suspend-Rows','Suspend-Counters')){
 $f=$ast.FindAll({param($n) $n -is [System.Management.Automation.Language.FunctionDefinitionAst] -and $n.Name -ceq $name},$true)
 if($f.Count -ne 1){throw "Expected one $name"};Invoke-Expression $f[0].Extent.Text
}
function S([string]$Cmd,[string]$Name,[int]$Seconds){return $script:mockText}
$script:mockText=@('mem_sleep=[s2idle] deep','pm_test=[none] freezer devices','success=5','fail=2','failed_freeze=2','failed_prepare=0','failed_suspend=0','failed_suspend_late=0','failed_suspend_noirq=0','failed_resume=0','failed_resume_early=0','failed_resume_noirq=0','slpi_crash_count=0') -join "`n"
$c=Suspend-Counters 'fixture';Need ($c.success -eq 5 -and $c.fail -eq 2 -and $c.slpi_crash_count -eq 0) 'counter parsing'
$real=$script:mockText;$script:mockText=$real.Replace('slpi_crash_count=0','slpi_crash_count=1');$bad=$false;try{Suspend-Counters 'bad'|Out-Null}catch{$bad=$true};Need $bad 'physical crash accepted'
$script:mockText=$real.Replace('[none] freezer','none [freezer]');$bad=$false;try{Suspend-Counters 'bad'|Out-Null}catch{$bad=$true};Need $bad 'pm_test accepted'
$line1='[ 50.100000] PM: suspend entry (s2idle)';$line2='[ 51.100000] PM: suspend exit'
$x=Suspend-Rows (@($line1,$line2,$line1,$line2) -join "`n") 50
Need ($x.pairs.Count -eq 1 -and !$x.pending -and $x.unpaired -eq 0) 'duplicate live/snapshot counted'
$x=Suspend-Rows (@('[ 50.050000] PM: suspend exit',$line1,$line2) -join "`n") 50
Need ($x.pairs.Count -eq 1 -and $x.leading_exit -eq 1 -and $x.unpaired -eq 0) 'prior crossing anchor incorrectly counted'
$x=Suspend-Rows ($line1+"`n"+$line2) 51.2;Need ($x.pairs.Count -eq 0) 'stale pair counted'
$x=Suspend-Rows $line1 50;Need ($x.pending -and $x.pairs.Count -eq 0) 'unpaired entry accepted'
$x=Suspend-Rows (@('[ 50.100000] PM: suspend entry (deep)',$line2) -join "`n") 50
Need ($x.other -eq 1 -and $x.pairs.Count -eq 0) 'wrong mode counted'
# Entry/exit alone in an aborted cycle is not a real successful transaction.
$x=Suspend-Rows ($line1+"`n"+$line2) 50;$successBefore=5;$successAfter=5
Need ($x.pairs.Count -eq 1 -and ($successAfter-$successBefore) -eq 0) 'aborted-pair case'
Write-Host 'PASS_HOST_ONLY_SUSPEND_PARSER (not physical sleep proof)'
