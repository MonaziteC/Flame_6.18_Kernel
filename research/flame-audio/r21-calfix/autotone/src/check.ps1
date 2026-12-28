$ErrorActionPreference='Stop'
$s=Get-Content -Raw ./Test-Auto.ps1
foreach($name in @('R21-MarkerMatches','Get-MediaProof','R21-PlaybackPhaseProof')){
 $a=$s.IndexOf("function $name")
 $b=$s.IndexOf("`n}",$a)
 Invoke-Expression $s.Substring($a,$b-$a+2)
}
function Mark($msg){Write-Host $msg}
$script:armOffset=0
$need=$s.Substring($s.IndexOf('    $needed=@(', $s.IndexOf('function R21-PlaybackPhaseProof')))
$need=$need.Substring(0,$need.IndexOf('$missing=@()'))
Invoke-Expression $need
$events=@($needed)+@(
'Flame normal media source app=69940 type=11 captured mask=0x3',
'Flame normal media source app=69940 type=15 captured mask=0xc',
'Flame normal ASM OPEN/FORMAT/PP ACK fe=1 session=2 app=69940',
'Flame normal ADM OPEN/MATRIX/PP ACK fe=1 session=2 app=69940 rx=513',
'Flame protected paired amp unmute readback PASS',
'Flame protected paired amp close readback PASS',
'Flame AFE normal RX BE released borrow; no STOP',
'Flame AFE protected RX STOP ACK','Flame AFE protected TX STOP ACK',
'Flame AFE protected RX group OFF ACK','Flame AFE protected TX group OFF ACK',
'Flame normal clean standby retired generation=1')
$t=($events|ForEach-Object{"[ 10.51] $_`n"}) -join ''
$r=R21-PlaybackPhaseProof $t 0 1 0
if($r.Generation -ne 1){throw 'failed cycle1'}
$u="[ 20.50] Flame normal clean standby new generation=2`n"+$t.Replace('generation=1','generation=2').Replace('rx=513','rx=514').Replace('protected paired amp unmute','SAFE 514 right on left off dual VI').Replace('69940','69936')
$r=R21-PlaybackPhaseProof ($t+$u) $t.Length 2 1
if ($r.Generation -ne 2){throw 'failed cycle2'}
foreach ($bad in @($t.Replace('0x3','0xf'),$t.Replace('0xc','0x4'),$t.Replace('69940 type=11','69936 type=11'),$t.Replace('rx=513','rx=514'),$t.Replace('session=2 app=69940 rx','session=4 app=69940 rx'),$t.Replace('close readback','other'))){
 $fail=$false
 try {$null=R21-PlaybackPhaseProof $bad 0 1 0} catch {$fail=$true}
 if(!$fail){throw 'negative case missed'}
}
'PASS 2 accepted + 6 rejected'
$i=$s.IndexOf('function R21-ObservePlaybackCycle')
Invoke-Expression $s.Substring($i,$s.IndexOf("`n}",$i)-$i+2)
function Assert-TonePackage {}
function R21-LiveCheck {}
function R21-CheckFreshServices {}
function Same-Phone {}
function R21-RprocCheck {}
function R21-AssertSingleCore {}
function Read-NativeCurrent {return 'init'}
function Phone($label,$cmd) {
 if($cmd -match 'am start'){ $script:count++ }
 return [pscustomobject]@{Out='ok'}
}
function R21-CompleteSafe {
 if ($script:count -eq 0) {return "init`n"}
 if ($script:count -eq 1) {return "init`n"+$t}
 return "init`n"+$t+$u
}
function Read-Tone {return "begin=$script:count frames=384000 done=0"}
function Read-Host {return 'y'}
$script:count=0
$ObserveSeconds=90
$one=R21-ObservePlaybackCycle 1 0 -1
$two=R21-ObservePlaybackCycle 2 $one.Generation $one.RetireEnd
if($script:count -ne 2 -or $two.Generation -ne 2){throw 'mock launch count'}
'PASS simulated 2-cycle run'
