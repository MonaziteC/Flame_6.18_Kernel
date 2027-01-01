# Offline synthetic and optional exact authorized historical native parser replay.
param([Parameter(Mandatory)][string]$Helper,[string]$PrivateReplay)
$ErrorActionPreference='Stop';Set-StrictMode -Version Latest
function Need([bool]$Ok,[string]$Why){if(!$Ok){throw $Why}}
. $Helper
function Fail([scriptblock]$S,[string]$Why){$f=$false;try{& $S}catch{$f=$true};Need $f $Why}
$rows=@('T+12ms SOURCE_CHANGE CAPTURE NV12 320x192 stride=384 planes=1 size=122880')
for($i=0;$i -lt 24;$i++){
 $y=@((24+7*$i),(205-5*$i),(40+(13*$i)%168),(48+(17*$i)%160)) -join ',';$pts=(1.0d+0.125d*$i).ToString('F6',[Globalization.CultureInfo]::InvariantCulture)
 $rows+=@("T+30ms FRAME n=$i bytes=110592 offset=0 seq=$i flags=00004011 ts=$pts y=$y expected=$y content=match timestamp=match")
}
$rows+=@('T+100ms CLEANUP end rc=0','T+101ms POST_RELEASE core status=HFI_READY_UNVERIFIED_FRAME profile=456','T+102ms RESULT status=PASS_HW_DECODE code=0 stage=complete submitted=24 consumed=24 frames=24 matched=24 ts_matches=24 source=1 stop=1 last=1 eos=1 cleaned=1')
$t=$rows-join "`n";$p=Test-R16NativeDecoderRows $t;Need ($p.Frames -eq 24 -and $p.Cleanup -eq 1) 'synthetic native positive failed'
Fail {Test-R16NativeDecoderRows (($rows|Where-Object{$_ -cnotmatch ' FRAME n=3 '})-join "`n")} 'missing native frame accepted'
Fail {Test-R16NativeDecoderRows ($t+"`n"+$rows[1])} 'duplicate native frame accepted'
Fail {Test-R16NativeDecoderRows ($t.Replace('ts=1.125000','ts=1.126000'))} 'wrong PTS accepted'
Fail {Test-R16NativeDecoderRows ($t.Replace('y=24,205,40,48 expected=24','y=0,205,40,48 expected=24'))} 'wrong pixel accepted'
Fail {Test-R16NativeDecoderRows ($t.Replace('CLEANUP end rc=0','CLEANUP end rc=1'))} 'failed cleanup accepted'
Fail {Test-R16NativeDecoderRows ($t.Replace('flags=00004011','flags=00004051'))} 'V4L2 error accepted'
$boot='00000000-1111-4222-8333-444444444444';$stage="/data/local/tmp/flame-venus-r16-stage-$boot-"+('a'*32);$c=Build-R16NativeDecoderCommand $boot '1234' 6789 $stage '/dev/video16' $true
Need ($c.Contains('flame_android_c2) = xY') -and $c.Contains('test ! -d /sys/module/venus_enc') -and $c.IndexOf('inputRestricted') -lt $c.IndexOf('--reviewed-once') -and $c.IndexOf('sha256sum') -lt $c.IndexOf('--reviewed-once') -and !$c.Contains('rm -') -and !$c.Contains('insmod ')) 'same-shell awake/asset/encoder guard invalid'
$c0=Build-R16NativeDecoderCommand $boot '1234' 6789 $stage '/dev/video16' $false;Need $c0.Contains('flame_android_c2) = xN') 'native-only mode property wrong'
Fail {Build-R16NativeDecoderCommand $boot '1234' 6789 '/tmp/stage' '/dev/video16' $false} 'unreviewed stage accepted'
if($PrivateReplay){$x=Test-R16NativeDecoderRows ([IO.File]::ReadAllText((Resolve-Path -LiteralPath $PrivateReplay)));Need ($x.Frames -eq 24 -and $x.TimestampMatches -eq 24) 'actual prior parser replay failed';Write-Host 'PASS historical exact native parser replay (not R16 hardware proof)'}
Write-Host 'PASS R16 native decoder parser and dispatch fixtures'
