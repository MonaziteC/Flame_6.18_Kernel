#requires -Version 5.1
# R16 reviewed parent adapter only. Root native decoder first; no encoder KO,
# no public actor, no module load/slot change/settings/retry/marker removal.
function Test-R16NativeDecoderRows([string]$Text){
 $rows=@($Text -split '\r?\n');$frames=@($rows|Where-Object{$_ -cmatch '^T\+\d+ms FRAME n='})
 Need ($frames.Count -eq 24) 'R16 actual decoder must return 24 independent frame rows'
 $src=@($rows|Where-Object{$_ -cmatch '^T\+\d+ms SOURCE_CHANGE CAPTURE NV12 320x192 '});Need ($src.Count -eq 1) 'R16 exact one native SOURCE_CHANGE absent'
 $m=[regex]::Match($src[0],'^T\+\d+ms SOURCE_CHANGE CAPTURE NV12 320x192 stride=(\d+) planes=1 size=(\d+)$')
 Need ($m.Success -and [int]$m.Groups[1].Value -ge 320 -and [int]$m.Groups[1].Value -le 4096 -and [long]$m.Groups[2].Value -ge 92160 -and [long]$m.Groups[2].Value -le 16777216) 'R16 native NV12 plane/stride bounds unproven'
 $size=[long]$m.Groups[2].Value;$baseSeq=-1L
 for($i=0;$i -lt 24;$i++){
  $m=[regex]::Match($frames[$i],'^T\+\d+ms FRAME n=(\d+) bytes=(\d+) offset=(\d+) seq=(\d+) flags=([0-9a-f]{8}) ts=(\d+\.\d{6}) y=(\d+),(\d+),(\d+),(\d+) expected=(\d+),(\d+),(\d+),(\d+) content=match timestamp=match$')
  Need ($m.Success -and [int]$m.Groups[1].Value -eq $i -and [long]$m.Groups[2].Value -gt 0 -and [long]$m.Groups[2].Value -le $size -and [int]$m.Groups[3].Value -eq 0 -and ([Convert]::ToUInt32($m.Groups[5].Value,16) -band 64) -eq 0) "R16 native frame row $i invalid"
  $seq=[long]$m.Groups[4].Value;if($i -eq 0){$baseSeq=$seq};Need ($seq -eq $baseSeq+$i) 'R16 native capture sequence not contiguous'
  $pts=[decimal]::Parse($m.Groups[6].Value,[Globalization.CultureInfo]::InvariantCulture);Need ($pts -eq (1.0d+0.125d*$i)) 'R16 native PTS mismatch'
  $expected=@((24+7*$i),(205-5*$i),(40+(13*$i)%168),(48+(17*$i)%160))
  for($j=0;$j -lt 4;$j++){
   $v=[int]$m.Groups[7+$j].Value;$e=[int]$m.Groups[11+$j].Value
   Need ($e -eq $expected[$j] -and $v -ge 0 -and $v -le 255 -and [math]::Abs($v-$e) -le 6) "R16 native pixel mismatch frame=$i quadrant=$j"
  }
 }
 $result='RESULT status=PASS_HW_DECODE code=0 stage=complete submitted=24 consumed=24 frames=24 matched=24 ts_matches=24 source=1 stop=1 last=1 eos=1 cleaned=1'
 Need (@($rows|Where-Object{$_ -cmatch '^T\+\d+ms RESULT status='}).Count -eq 1 -and @($rows|Where-Object{$_ -cmatch ('^T\+\d+ms '+[regex]::Escape($result)+'$')}).Count -eq 1) 'R16 exact native cleanup/result incomplete'
 Need (@($rows|Where-Object{$_ -cmatch '^T\+\d+ms CLEANUP end rc=0$'}).Count -eq 1 -and @($rows|Where-Object{$_ -cmatch '^T\+\d+ms POST_RELEASE core status=HFI_READY_UNVERIFIED_FRAME profile=456$'}).Count -eq 1) 'R16 native actual cleanup/HFI release row invalid'
 return [pscustomobject]@{Status='PASS_NATIVE_FRAME_ROWS';Frames=24;Matched=24;TimestampMatches=24;Cleanup=1;Eos=1}
}
function Build-R16NativeDecoderCommand([string]$Boot,[string]$SystemPid,[long]$SystemStart,[string]$Stage,[string]$Node,[bool]$PublicMode){
 Need ($Boot -cmatch '^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$' -and $SystemPid -cmatch '^[1-9][0-9]{0,9}$' -and $SystemStart -gt 0 -and $Stage -cmatch ('^/data/local/tmp/flame-venus-r16-stage-'+$Boot+'-[0-9a-f]{32}$') -and $Node -cmatch '^/dev/video[0-9]{1,3}$') 'R16 native decoder dispatch identities invalid'
 $wake='test x$(dumpsys power | grep -E ''^[[:space:]]*mWakefulness(Raw)?=(Awake|Asleep|Dozing|Dreaming)[[:space:]]*$'' | sed ''s/.*=//'' | sort -u) = xAwake'
 $changing='test x$(dumpsys power | grep -E ''^[[:space:]]*mWakefulnessChanging=(true|false)[[:space:]]*$'' | sed ''s/.*=//'' | sort -u) = xfalse'
 $lock='test x$(dumpsys window policy | grep -E ''^[[:space:]]*inputRestricted=(true|false)[[:space:]]*$'' | sed ''s/.*=//'' | sort -u) = xfalse'
 $pub=if($PublicMode){'Y'}else{'N'}
 $steps=@(('test x$(cat /proc/sys/kernel/random/boot_id) = x'+$Boot),('test x$(pidof system_server) = x'+$SystemPid),('test x$(awk ''{print $22}'' /proc/'+$SystemPid+'/stat) = x'+$SystemStart),'test x$(getenforce) = xEnforcing','test x$(id -u) = x0','test x$(getprop ro.product.vendor.device) = xflame','test x$(getprop ro.hardware) = xsm8150','(test x$(getprop ro.boot.slot_suffix) = x_b || test x$(getprop ro.boot.slot_suffix) = xb)','test x$(getprop sys.boot_completed) = x1','test x$(uname -r) = x6.18.39-4k-g3dd93d5f1d92-dirty-f25-r16-late-joint','test x$(sha256sum /sys/kernel/notes | awk ''{print $1}'') = x0e1480586e0aa33ab4d4fec463172415d7435db7dc71b24378adf62f1ef9f645',
  'test x$(getprop vendor.flame.venus.public.enable) = x0','test x$(getprop vendor.flame.venus.public.decision) = xpending',$wake,$changing,$lock,
  'test ! -d /sys/module/venus_enc','test x$(cat /sys/module/flame_venus_gate/parameters/result) = xGREADY','test x$(cat /sys/module/venus_core/parameters/flame_sm8150_decode) = xY','test x$(cat /sys/module/venus_core/parameters/flame_sm8150_qtbl) = x456',('test x$(cat /sys/module/venus_dec/parameters/flame_android_c2) = x'+$pub),
  ('test x$(cat /sys/class/video4linux/'+$Node.Substring(5)+'/name) = xqcom-venus-decoder'),('readlink -f /sys/class/video4linux/'+$Node.Substring(5)+'/device | grep -Eq ''/aa00000\.video-codec(/|$)'''),'grep -Fxq ''HFI_READY_UNVERIFIED_FRAME profile=456'' /sys/bus/platform/devices/aa00000.video-codec/flame_status',('test -c '+$Node),('test x$(stat -c %u:%a '+$Stage+') = x0:700'),
  ('test x$(sha256sum '+$Stage+'/venus_probe | awk ''{print $1}'') = x246c2208a0c1f9a999a7b4ba5ebd7fbcf7b17ccb3e90243ccc9729405f3c2e1e'),('test x$(sha256sum '+$Stage+'/fixture.h264 | awk ''{print $1}'') = x57663a584bd979aa91154849f93bdc441e6b9e20287bf1407c1a8f7037ffdafd'),
  ($Stage+'/venus_probe --reviewed-once '+$Node+' '+$Stage+'/fixture.h264 '+$Boot+' 456'))
 return $steps -join ' && '
}
function Invoke-R16NativeDecoder([string]$Probe,[string]$Fixture,[string]$RemoteStage,[string]$Node,[bool]$PublicMode){
 foreach($f in @('Need','A','S','Same-Boot','Healthy','Need-Awake','Check-Alerts','Check-Hash','Kernel-LastStamp','Start-HostAdb','Stop-Host','Native-EndRows','Request-R16SensorStage')){if(!(Get-Command $f -ErrorAction SilentlyContinue)){throw "Sealed parent missing $f"}}
 Need ((Get-FileHash -LiteralPath $Probe -Algorithm SHA256).Hash.ToLowerInvariant() -ceq '246c2208a0c1f9a999a7b4ba5ebd7fbcf7b17ccb3e90243ccc9729405f3c2e1e' -and (Get-FileHash -LiteralPath $Fixture -Algorithm SHA256).Hash.ToLowerInvariant() -ceq '57663a584bd979aa91154849f93bdc441e6b9e20287bf1407c1a8f7037ffdafd') 'Wrong exact native decoder assets'
 Same-Boot;Healthy;Need-Awake 'R16 native decoder staging';Check-Alerts 'R16 native decoder staging'
 [void](A @('push',$Probe,"$RemoteStage/venus_probe") 'r16-native-decoder-probe-push' 20);[void](S "chmod 700 $RemoteStage/venus_probe" 'r16-native-decoder-probe-mode');Check-Hash "$RemoteStage/venus_probe" '246c2208a0c1f9a999a7b4ba5ebd7fbcf7b17ccb3e90243ccc9729405f3c2e1e'
 [void](A @('push',$Fixture,"$RemoteStage/fixture.h264") 'r16-native-decoder-fixture-push' 20);[void](S "chmod 400 $RemoteStage/fixture.h264" 'r16-native-decoder-fixture-mode');Check-Hash "$RemoteStage/fixture.h264" '57663a584bd979aa91154849f93bdc441e6b9e20287bf1407c1a8f7037ffdafd'
 Request-R16SensorStage $sg 'before-native-decoder';Same-Boot;Healthy;Need-Awake 'before actual R16 native decoder'
 $anchor=Kernel-LastStamp (S 'dmesg' 'r16-native-decoder-pre-anchor' 10);Need ($anchor -ge 0 -and $live.Host.Alive) 'Native decoder current printk anchor unavailable'
 $cmd=Build-R16NativeDecoderCommand $boot $systemPid $systemStart $RemoteStage $Node $PublicMode
 $mark=Join-Path $logRoot ('boot-'+$boot+'.native-decoder-attempted');$f=[IO.File]::Open($mark,[IO.FileMode]::CreateNew,[IO.FileAccess]::Write,[IO.FileShare]::None);$f.Dispose()
 # Native executable owns a separate atomic remote once marker; do not clear it.
 $job=Start-HostAdb @('shell',$cmd) 'r16-native-decoder-actual';$r=$null;$monitorError=$null;$watch=[Diagnostics.Stopwatch]::StartNew();$next=5000
 try{
  while($job.Host.Alive -and $watch.ElapsedMilliseconds -lt 75000){
   Start-Sleep -Milliseconds 500
   if($job.Host.Alive -and $watch.ElapsedMilliseconds -ge $next){$next=$watch.ElapsedMilliseconds+5000;try{Same-Boot;Healthy;Need-Awake 'native decoder live';Check-Alerts 'native decoder live'}catch{$monitorError=$_.Exception.Message;break}}
  }
  $remaining=[Math]::Max(0,85000-[int]$watch.ElapsedMilliseconds);$r=$job.Host.End($remaining,$false);$stdout=[FlameR13JointHost.Job]::ReadText($job.Out)
  [IO.File]::WriteAllText((Join-Path $run 'native-decoder.stdout.txt'),$stdout,[Text.UTF8Encoding]::new($false))
  Need ($null -eq $monitorError) "Native decoder live guard changed: $monitorError";Need ($r.Code -eq 0 -and $r.NaturalExit -and $r.DrainComplete) 'Native decoder outcome unknown; no retry or reset'
 }finally{Stop-Host $job}
 $parsed=Test-R16NativeDecoderRows $stdout
 Same-Boot;Healthy;Need-Awake 'after native decoder';Check-Alerts 'after native decoder'
 $post=S 'dmesg' 'r16-native-decoder-end-snapshot' 10;$liveText=[FlameR13JointHost.Job]::ReadText($live.Out)
 $endRows=@(Native-EndRows ($liveText+"`n"+$post) $anchor);Need ($endRows.Count -eq 1) 'Native decoder actual firmware END absent or duplicate'
 $endRows|Set-Content -LiteralPath (Join-Path $run 'native-decoder.actual-end.txt') -Encoding UTF8
 Need ((S 'cat /sys/bus/platform/devices/aa00000.video-codec/flame_status' 'r16-native-decoder-post-HFI') -ceq 'HFI_READY_UNVERIFIED_FRAME profile=456') 'Native decoder HFI unhealthy after release'
 Request-R16SensorStage $sg 'after-native-decoder';Same-Boot;Healthy;Check-Alerts 'after native decoder stage'
 $res=[ordered]@{status='PASS_NATIVE_R16_AVC_24';frames=$parsed.Frames;matched=$parsed.Matched;ts_matches=$parsed.TimestampMatches;eos=1;cleaned=1;actual_end_count=1;anchor=$anchor;node=$Node;boot=$boot;public_codec2='NOT_TESTED_BY_NATIVE'}
 $res|ConvertTo-Json|Set-Content -LiteralPath (Join-Path $run 'native-decoder-result.json') -Encoding UTF8
 return [pscustomobject]$res
}
