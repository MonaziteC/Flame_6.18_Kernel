param([string]$Kit,[string]$Trace)
$ErrorActionPreference='Stop'
$s=Get-Content -Raw (Join-Path $Kit 'Enable-Sound.ps1')
$start=Get-Content -Raw (Join-Path $Kit 'Start-Sound.ps1')
foreach($name in @('Test-Ready','R21-MarkerMatches','R21-Stage5OrderedProof','R21-AssertSingleCore','Has-ObservedFault')){
 $src=if ($name -eq 'Test-Ready') {$start} else {$s}
 $i=$src.IndexOf("function $name")
 if ($i -lt 0) {throw $name}
 $j=$src.IndexOf("`n}",$i)
 Invoke-Expression $src.Substring($i,$j-$i+2)
}
foreach($v in @(0,1,12,100,119,120,121,130,199,200,999,1000,9999)){
 if ((Test-Ready "flame _b 1 2000 $v.02 482.10") -ne ($v -ge 120)){throw "time $v"}
}
foreach($bad in @('coral _b 1 2000','flame _a 1 2000','flame _b 0 2000','flame _b 1 0')){
 if (Test-Ready "$bad 130.04 123.21"){throw 'invalid target'}
}
$t=Get-Content -LiteralPath $Trace -Raw
R21-AssertSingleCore $t
if (Has-ObservedFault $t){throw 'Unexpected event'}
foreach($bad in @(($t+$t),$t.Replace('MAP ACK','BAD'))){
 $reject=$false
 try {R21-AssertSingleCore $bad} catch {$reject=$true}
 if (!$reject){throw 'invalid ticket'}
}
if ($s -match 'Read-Host|audiocheck|\.apk|am start|media_session|tinymix'){throw 'unexpected player or mixer operation'}
Write-Host 'PASS target, uptime, exact single registration, duplicate/missing ACK and no auto player'
