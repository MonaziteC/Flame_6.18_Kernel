#requires -Version 5.1
# Source-only R16 parent adapter. Never standalone, never boots, insmods, sets
# properties, changes screen policy or clears markers. Parent must prove stable
# R16 baseline, same exact matched modules and one prior gate, live SSC nonce,
# actual awake PM, identity, and a continuous kernel collector before calling.
function Test-R16NativeMask([string]$Text) {
 $m0=[regex]::Match($Text.Trim(),'^valid=1 raw=(0x[0-9a-f]+|0) admitted=(0x[0-9a-f]+|0) optin=1 ready=1$')
 if(!$m0.Success){throw 'Exact firmware encoder mask unavailable'}
 $raw=[Convert]::ToUInt64(($m0.Groups[1].Value -replace '^0x',''),16)
 $admitted=[Convert]::ToUInt64(($m0.Groups[2].Value -replace '^0x',''),16)
 if($raw -gt [uint32]::MaxValue -or $admitted -ne ($raw -band 0x2002)){throw 'Firmware encoder admission differs from actual AVC/HEVC intersection'}
 [pscustomobject]@{Raw=$raw;Admitted=$admitted}
}
function Get-R16NativePlan($Mask) {
 $rows=@()
 if($Mask.Admitted -band 2){foreach($size in @('640x480','1280x720')){$rows += [pscustomobject]@{Codec='avc';Size=$size;Label=('avc-'+$size)}}}
 if($Mask.Admitted -band 8192){foreach($size in @('640x480','1280x720')){$rows += [pscustomobject]@{Codec='hevc';Size=$size;Label=('hevc-'+$size)}}}
 return $rows
}
function Test-R16NativeRows([string]$Text,[string]$Codec,[string]$Size){
 if($Codec -cnotin @('avc','hevc') -or $Size -cnotin @('640x480','1280x720')){throw 'Invalid qualification tuple'}
 $rows=@($Text -split '\r?\n')
 $begin='BEGIN codec='+$Codec+' geometry='+$Size+' fps=30 frames=24'
 if(@($rows|Where-Object{$_ -ceq $begin}).Count -ne 1){throw 'Native BEGIN absent or repeated'}
 $frames=@($rows|Where-Object{$_ -cmatch '^FRAME index='})
 if($frames.Count -ne 24){throw 'Native frame count is not 24'}
 for($i=0;$i -lt 24;$i++){
  $m0=[regex]::Match($frames[$i],'^FRAME index=(\d+) pts_us=(\d+) bytes=(\d+) flags=([0-9a-f]+)$')
  if(!$m0.Success -or [int]$m0.Groups[1].Value -ne $i -or [long]$m0.Groups[2].Value -ne (1000000+33333*$i) -or [long]$m0.Groups[3].Value -le 0 -or ([Convert]::ToUInt32($m0.Groups[4].Value,16) -band 64)){throw "Invalid encoded frame row $i"}
 }
 $sets=if($Codec -ceq 'avc'){6}else{7}
 $result="NATIVE_RESULT PASS coded=24 input_returned=25 eos=1 eos_returned=1 sets=$sets cleanup=ioctl_ok"
 if(@($rows|Where-Object{$_ -ceq $result}).Count -ne 1 -or @($rows|Where-Object{$_ -cmatch '^EOS payload=\d+$'}).Count -ne 1 -or @($rows|Where-Object{$_ -cmatch '^FAIL|^NATIVE_RESULT FAIL'}).Count){throw 'Native frame/EOS/cleanup receipt missing or failure'}
}
function Get-R16EncoderKernelWindow([string]$Text,[double]$Anchor) {
 if($Anchor -lt 0){throw 'No exact kernel timestamp anchor'}
 $rows=@()
 foreach($l in ($Text -split '\r?\n')){
  $m0=[regex]::Match($l,'^\s*(?:<\d+>)?\[\s*(\d+\.\d+)\]')
  if($m0.Success -and [double]::Parse($m0.Groups[1].Value,[Globalization.CultureInfo]::InvariantCulture) -gt $Anchor){$rows+=$l}
 }
 $rows=@($rows|Sort-Object -Unique)
 $ends=@($rows|Where-Object{$_ -cmatch 'qcom-venus aa00000\.video-codec: SM8150 encoder release outcome=END status=0$'})
 $errors=@($rows|Where-Object{$_ -match 'SM8150 encoder release (?:failed|outcome=(?:ABORT|PAS_STOPPED|QUARANTINED))|HFI_ERR_SYS_FATAL|watchdog timeout|arm-smmu.{0,80}fault|iommu.{0,80}fault'})
 if($ends.Count -ne 1 -or $errors.Count){throw 'Independent actual encoder END missing, repeated, or hardware failure'}
 return ($rows -join "`n")
}
function Build-R16EncoderDispatchCommand([string]$Boot,[string]$SystemPid,[long]$SystemStart,[string]$Stage,[string]$Node,[string]$Sha,[string]$Codec,[string]$Size,[bool]$First){
 if($Boot -cnotmatch '^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$' -or $SystemPid -cnotmatch '^[1-9][0-9]{0,9}$' -or $SystemStart -le 0 -or
    $Stage -cnotmatch ('^/data/local/tmp/flame-venus-r16-stage-'+$Boot+'-[0-9a-f]{32}$') -or $Node -cnotmatch '^/dev/video[0-9]{1,3}$' -or
    $Sha -cnotmatch '^[a-f0-9]{64}$' -or $Codec -cnotin @('avc','hevc') -or $Size -cnotin @('640x480','1280x720')){throw 'Invalid exact encoder dispatch identity'}
 $label="$Codec-$Size";$marker="/data/local/tmp/flame-r16-encoder-$Boot";$dir="$marker/$label";$remote="$Stage/flame_native_encode_probe";$output="$dir/out.es"
 $wake='test x$(dumpsys power | grep -E ''^[[:space:]]*mWakefulness(Raw)?=(Awake|Asleep|Dozing|Dreaming)[[:space:]]*$'' | sed ''s/.*=//'' | sort -u) = xAwake'
 $changing='test x$(dumpsys power | grep -E ''^[[:space:]]*mWakefulnessChanging=(true|false)[[:space:]]*$'' | sed ''s/.*=//'' | sort -u) = xfalse'
 $lock='test x$(dumpsys window policy | grep -E ''^[[:space:]]*inputRestricted=(true|false)[[:space:]]*$'' | sed ''s/.*=//'' | sort -u) = xfalse'
 $steps=@(('test x$(cat /proc/sys/kernel/random/boot_id) = x'+$Boot),('test x$(pidof system_server) = x'+$SystemPid),('test x$(awk ''{print $22}'' /proc/'+$SystemPid+'/stat) = x'+$SystemStart),'test x$(getenforce) = xEnforcing','test x$(id -u) = x0','test x$(getprop ro.product.vendor.device) = xflame','test x$(getprop sys.boot_completed) = x1',
   $wake,$changing,$lock,'test x$(cat /sys/module/venus_core/parameters/flame_sm8150_encode) = xY','test x$(cat /sys/module/venus_enc/parameters/flame_native_encode) = xY',
   ('test x$(cat /sys/class/video4linux/'+$Node.Substring(5)+'/name) = xqcom-venus-encoder'),('test -c '+$Node),('test x$(stat -c %u:%a '+$Stage+') = x0:700'),('test x$(sha256sum '+$remote+' | awk ''{print $1}'') = x'+$Sha),'umask 077')
 if($First){$steps+=("mkdir $marker")}else{$steps+=("test -d $marker && test ! -L $marker");$steps+=('test x$(stat -c %u:%a '+$marker+') = x0:700')}
 $steps+=("mkdir $dir")
 $steps+=("$remote --reviewed-native $Node $Codec $Size $output")
 return $steps -join ' && '
}
function Invoke-R16NativeEncode {
 [CmdletBinding()]
 param([Parameter(Mandatory)][string]$ProbePath,[Parameter(Mandatory)][string]$ProbeSHA,
       [Parameter(Mandatory)][string]$RemoteStage,[Parameter(Mandatory)][string]$ExpectedBoot,
       [Parameter(Mandatory)][string]$ExpectedNode,[Parameter(Mandatory)][string]$ExpectedSystemPid,[Parameter(Mandatory)][long]$ExpectedSystemStart,[Parameter(Mandatory)][scriptblock]$RequestFreshSensorStage)
 # Exact identities and sensor stages supplied only by sealed parent, not a
 # boolean from user. Every hardware tuple consumes an atomic remote marker.
 foreach($name in @('Need','A','S','Same-Boot','Healthy','Need-Awake','Check-Alerts','Check-Hash','Kernel-LastStamp','Start-HostAdb','Stop-Host')){if(!(Get-Command $name -ErrorAction SilentlyContinue)){throw "Sealed parent function missing: $name"}}
 if($ProbeSHA -cnotmatch '^[0-9a-f]{64}$' -or $RemoteStage -cnotmatch '^/data/local/tmp/flame-[a-zA-Z0-9._-]+$' -or $ExpectedBoot -cnotmatch '^[0-9a-f-]{36}$' -or $ExpectedNode -cnotmatch '^/dev/video[0-9]{1,3}$'){throw 'Invalid exact parent candidate pins'}
 Need ($null -ne $live -and $live.Host.Alive) 'No continuous kernel collector'
 Need ((Get-FileHash -LiteralPath $ProbePath -Algorithm SHA256).Hash.ToLowerInvariant() -ceq $ProbeSHA) 'Wrong native encoder probe bytes'
 Same-Boot;Healthy;Need-Awake 'r16-before-encoder-preflight';Check-Alerts 'r16-before-encoder-preflight'
 Need ((S 'cat /proc/sys/kernel/random/boot_id' 'r16-encoder-boot') -ceq $ExpectedBoot) 'Wrong exact kernel boot'
 Need ((S 'cat /sys/module/venus_core/parameters/flame_sm8150_encode' 'r16-encoder-core-optin') -ceq 'Y') 'Core encode opt-in not active'
 Need ((S 'cat /sys/module/venus_enc/parameters/flame_native_encode' 'r16-encoder-module-optin') -ceq 'Y') 'Native encoder module opt-in not active'
 Need ((S 'cat /sys/bus/platform/devices/aa00000.video-codec/flame_status' 'r16-encoder-core-live') -ceq 'HFI_READY_UNVERIFIED_FRAME profile=456') 'Core HFI no longer ready'
 $mask=Test-R16NativeMask (S 'cat /sys/bus/platform/devices/aa00000.video-codec/flame_encoder_fw' 'r16-encoder-fw-mask')
 $plan=@(Get-R16NativePlan $mask)
 if(!$plan.Count){throw 'Actual firmware mask admits no AVC/HEVC encoder; no hardware action'}
 $nodeInventory=S 'for n in /sys/class/video4linux/video*; do [ -r $n/name ] || continue; echo ${n##*/}:$(cat $n/name):$(readlink -f $n/device); done' 'r16-physical-encoder'
 $nodes=@()
 foreach($line in ($nodeInventory -split '\r?\n')){if($line -cmatch '^(video[0-9]{1,3}):qcom-venus-encoder:.*/aa00000\.video-codec(?:/.*)?$'){$nodes+='/dev/'+$Matches[1]}}
 Need ($nodes.Count -eq 1 -and $nodes[0] -ceq $ExpectedNode) 'Physical encoder identity not unique'
 $remote="$RemoteStage/flame_native_encode_probe"
 [void](A @('push',$ProbePath,$remote) 'r16-encoder-probe-push' 20)
 [void](S "chmod 700 $remote" 'r16-encoder-probe-mode')
 Check-Hash $remote $ProbeSHA
 $marker="/data/local/tmp/flame-r16-encoder-$ExpectedBoot"
 Need ((A @('shell',"test ! -e $marker") 'r16-no-prior-encoder-attempt' 8 -Optional).Code -eq 0) 'Encoder attempt already recorded this boot; never remove it'
 $batch=Join-Path $run 'native-encoder'
 if(Test-Path -LiteralPath $batch){throw 'Local encoder run path already exists'}
 [void](New-Item -ItemType Directory -Path $batch -ErrorAction Stop)
 $done=@()
 foreach($tuple in $plan){
  $label=$tuple.Label
  & $RequestFreshSensorStage ("before-encoder-"+$label)
  Same-Boot;Healthy;Need-Awake ("r16-before-"+$label);Check-Alerts ("r16-before-"+$label)
  $anchor=Kernel-LastStamp (S 'dmesg' ("r16-anchor-"+$label) 10)
  Need ($anchor -ge 0 -and $live.Host.Alive) 'No actual monotonic log anchor'
  $local=Join-Path $batch $label
  [void](New-Item -ItemType Directory -Path $local -ErrorAction Stop)
  $attemptLocal=Join-Path $local 'attempt.once'
  $fs=[IO.File]::Open($attemptLocal,[IO.FileMode]::CreateNew,[IO.FileAccess]::Write,[IO.FileShare]::None);$fs.Dispose()
  $dir="$marker/$label";$output="$dir/out.es"
  # First remote mkdir irrevocable even if adb disconnects. Per-tuple mkdir
  # means never repeat an ambiguous encode session; no cleanup or marker deletion.
  $cmd=Build-R16EncoderDispatchCommand $ExpectedBoot $ExpectedSystemPid $ExpectedSystemStart $RemoteStage $ExpectedNode $ProbeSHA $tuple.Codec $tuple.Size (!$done.Count)
  Need-Awake ("r16-dispatch-"+$label)
  $job=Start-HostAdb @('shell',$cmd) ("r16-native-"+$label)
  $r=$null;$monitorError=$null;$watch=[Diagnostics.Stopwatch]::StartNew();$nextMonitor=5000
  try{
   while($job.Host.Alive -and $watch.ElapsedMilliseconds -lt 75000){
    Start-Sleep -Milliseconds 1000
    if($job.Host.Alive -and $watch.ElapsedMilliseconds -ge $nextMonitor){
     $nextMonitor=$watch.ElapsedMilliseconds+5000
     try{Same-Boot;Healthy;Need-Awake ("r16-running-"+$label);Check-Alerts ("r16-running-"+$label)}
     catch{$monitorError=$_.Exception.Message;break}
    }
   }
   # If a guard changed while the remote probe was in flight, allow its bounded
   # own cleanup to complete. Never start a second probe on this boot.
   $remaining=[Math]::Max(0,85000-[int]$watch.ElapsedMilliseconds)
   $r=$job.Host.End($remaining,$false)
   $stdout=[FlameR13JointHost.Job]::ReadText($job.Out)
   [IO.File]::WriteAllText((Join-Path $local 'native.stdout'),$stdout,[Text.UTF8Encoding]::new($false))
   Need ($null -eq $monitorError) "Live hardware guard changed during encode: $monitorError"
   Need ($r.Code -eq 0 -and $r.NaturalExit -and $r.DrainComplete) 'Native probe did not complete naturally; retain marker, no retry'
  }finally{Stop-Host $job}
  Test-R16NativeRows $stdout $tuple.Codec $tuple.Size
  Same-Boot;Healthy;Need-Awake ("r16-after-"+$label);Check-Alerts ("r16-after-"+$label)
  $snapshot=S 'dmesg' ("r16-end-"+$label) 10
  $liveText=[FlameR13JointHost.Job]::ReadText($live.Out)
  $window=Get-R16EncoderKernelWindow ($liveText+"`n"+$snapshot) $anchor
  [IO.File]::WriteAllText((Join-Path $local 'kernel.window'),$window,[Text.UTF8Encoding]::new($false))
  $hashRow=(S "sha256sum $output" ("r16-bitstream-sha-"+$label)) -split '\s+'
  Need ($hashRow.Count -ge 2 -and $hashRow[0] -cmatch '^[0-9a-f]{64}$') 'No exact remote encoded stream hash'
  $target=Join-Path $local 'out.es'
  [void](A @('pull',$output,$target) ("r16-pull-"+$label) 35)
  Need ((Get-Item -LiteralPath $target).Length -gt 0 -and (Get-Item -LiteralPath $target).Length -lt 64MB) 'Encoded stream bounds invalid'
  Need ((Get-FileHash -LiteralPath $target -Algorithm SHA256).Hash.ToLowerInvariant() -ceq $hashRow[0]) 'Encoded stream transport hash mismatch'
  & $RequestFreshSensorStage ("after-encoder-"+$label)
  Same-Boot;Healthy;Check-Alerts ("r16-next-"+$label)
  $done += [pscustomobject]@{codec=$tuple.Codec;size=$tuple.Size;native_frames=24;cleanup_end_count=1;bitstream_sha256=$hashRow[0];anchor=$anchor;status='NATIVE_ROWS_PASS_INDEPENDENT_BITSTREAM_PENDING'}
 }
 [IO.File]::WriteAllText((Join-Path $batch 'native-receipts.json'),($done|ConvertTo-Json -Depth 4),[Text.UTF8Encoding]::new($false))
 return [pscustomobject]@{actual_fw_mask=$mask.Raw;admitted=$mask.Admitted;results=$done;status='COLLECTED_NATIVE_EVIDENCE_NOT_PUBLIC_C2';marker=$marker}
}
