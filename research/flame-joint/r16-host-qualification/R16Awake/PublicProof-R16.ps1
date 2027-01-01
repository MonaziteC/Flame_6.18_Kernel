# R15 public AVC qualification helper. Dot-source only in reviewed parent.
# No module loads, restart/cleanup of hardware, root change, power or settings.
# The caller owns one-shot marker, sensor window, failure withdrawal and evidence.
# Live PID-filtered logcat readers protect new READY and app proof from a noisy ring.
# Historical REGISTERED log is not required; a live read-only HIDL trait dump is.
$script:R15ServiceLog=$null
$script:R15AppLog=$null
function Start-R15TaggedLog([string]$Tag,[string]$ProcessId,[string]$Name){
 Need (@('FlamePublicCodec2','FlamePublicProof') -ccontains $Tag -and $ProcessId -cmatch '^[1-9][0-9]{0,9}$') 'Invalid proof collector identity'
 $j=Start-HostAdb @('logcat','-b','main','-v','epoch',('--pid='+$ProcessId),'-T','1','-s',($Tag+':V')) $Name
 Start-Sleep -Milliseconds 350
 Need ($j.Host.Alive) 'PID-filtered live logcat could not start'
 $j
}
function Get-R15TaggedRows([string]$Tag,[string]$Name) {
 Need (@('FlamePublicCodec2','FlamePublicProof') -ccontains $Tag) 'Unexpected proof log tag'
 if($Tag -ceq 'FlamePublicCodec2'){$j=$script:R15ServiceLog}else{$j=$script:R15AppLog}
 Need ($null -ne $j -and $j.Host.Alive) ('PID-filtered live logcat unavailable: '+$Tag)
 Need ((Get-Item -LiteralPath $j.Out).Length -lt 4194304) 'Proof collector byte cap exceeded'
 $t=[FlameR13JointHost.Job]::ReadText($j.Out)
 # Ignore an incomplete final line while the live collector is appending.
 if($t.Length -gt 0 -and !$t.EndsWith([string][char]10)){
  $n=$t.LastIndexOf([char]10);if($n -lt 0){$t=''}else{$t=$t.Substring(0,$n+1)}
 }
 $pat='^\s*(\d+\.\d+)\s+(\d+)\s+(\d+)\s+[VDIWEFAS]\s+'+[regex]::Escape($Tag)+'\s*:\s?(.*)$'
 foreach($line in ($t -split '\r?\n')){
  $z=[regex]::Match($line,$pat)
  if($z.Success){ [pscustomobject]@{Epoch=[double]::Parse($z.Groups[1].Value,[Globalization.CultureInfo]::InvariantCulture);Pid=$z.Groups[2].Value;Message=$z.Groups[4].Value} }
 }
}
function Get-R15HidlPid {
 $rows=@(((S 'lshal' 'public-live-hidl' 20) -split '\r?\n') | Where-Object {$_ -cmatch '(?:^|\s)android\.hardware\.media\.c2@1\.0::IComponentStore/flame_venus(?:\s|$)'})
 Need ($rows.Count -eq 1) 'Exactly one registered flame_venus HIDL store required'
 $x=[regex]::Match($rows[0],'^\s*DM\s+Y\s+android\.hardware\.media\.c2@1\.0::IComponentStore/flame_venus\s+\d+/\d+\s+([1-9][0-9]{0,9})(?:\s|$)')
 Need $x.Success 'HIDL flame_venus not live released vendor-manifest instance with PID'
 $x.Groups[1].Value
}
function Test-R15LiveStoreDump([string]$Text) {
 # Exact real HIDL 1.0 debug content, immutable reviewed one-decoder metadata.
 $rows=@(($Text -split '\r?\n')|ForEach-Object{$_.Trim()}|Where-Object{$_})
 $want=@('Beginning of dump -- C2ComponentStore: android.componentStore.flame_venus','Supported components:','name: c2.flame.venus.avc.decoder','domain: 1','kind: 1','rank: 65536','mediaType: video/avc','aliases:','Active components:','NONE','End of dump -- C2ComponentStore: android.componentStore.flame_venus')
 Need ($rows.Count -eq $want.Count -and ($rows -join "`n") -ceq ($want -join "`n")) 'Live HIDL dump lacks exact narrow static decoder or empty active roster'
}
function Get-R15PublicProcess([string]$ProcessId,[string]$Kind) {
 Need ($ProcessId -cmatch '^[1-9][0-9]{0,9}$' -and @('service','app') -ccontains $Kind) 'Invalid proof process request'
 $line=S "cat /proc/$ProcessId/stat" ('public-'+$Kind+'-stat')
 $a=$line.IndexOf('(');$b=$line.LastIndexOf(')')
 Need ($a -gt 0 -and $b -gt $a -and $line.Substring(0,$a).Trim() -ceq $ProcessId) 'Public proc stat PID mismatch'
 $f=@($line.Substring($b+1).Trim() -split '\s+')
 Need ($f.Count -ge 20 -and $f[0] -cmatch '^[A-Za-z]$' -and @('Z','X','x') -cnotcontains $f[0] -and $f[19] -cmatch '^[1-9][0-9]{0,18}$') 'Public process state/starttime not proven'
 $st=S "cat /proc/$ProcessId/status" ('public-'+$Kind+'-uid')
 $uid=[regex]::Match($st,'(?m)^Uid:\s+(\d+)\s+(\d+)\s+(\d+)\s+(\d+)\s*$')
 Need ($uid.Success -and $uid.Groups[1].Value -ceq $uid.Groups[2].Value -and $uid.Groups[1].Value -ceq $uid.Groups[3].Value -and $uid.Groups[1].Value -ceq $uid.Groups[4].Value) 'Public process UIDs differ or unavailable'
 $u=[long]$uid.Groups[1].Value
 $ctx=(S "cat /proc/$ProcessId/attr/current" ('public-'+$Kind+'-context')).TrimEnd([char]0)
 if($Kind -ceq 'service'){
  Need ($u -eq 1046 -and $ctx -ceq 'u:r:mediacodec:s0') 'Public service UID/domain mismatch'
  $grp=[regex]::Match($st,'(?m)^Groups:[ \t]*([^\r\n]*)$');Need ($grp.Success -and ($grp.Groups[1].Value.Trim() -split '\s+') -ccontains '1006') 'Public service missing camera DAC group'
  Need ((S "readlink -f /proc/$ProcessId/exe" 'public-service-exe') -ceq '/vendor/bin/hw/android.hardware.media.c2-default-service') 'Wrong live public service executable'
 }else{
  Need ($u -ge 10000 -and $ctx -cmatch '^u:r:untrusted_app(?:_[0-9]+)?:s0(?::c[0-9]+(?:,c[0-9]+)*)?$') 'Proof app not ordinary untrusted-app UID/domain'
  $cmd=(S "tr -d '\000' < /proc/$ProcessId/cmdline" 'public-app-cmdline')
  Need ($cmd -ceq 'org.flame.publiccodec') 'Wrong live app process'
 }
 [pscustomobject]@{Pid=$ProcessId;Ticks=$f[19];Token=($ProcessId+':'+$f[19]);Uid=$u;Context=$ctx}
}
function Assert-R15PublicService($State,[switch]$RequireReady) {
 Same-Boot
 $p=Get-R15PublicProcess $State.Process.Pid 'service'
 Need ($p.Token -ceq $State.Process.Token) 'Public service process restarted; no retry'
 if($RequireReady){
  Need ((Get-R15HidlPid) -ceq $State.Process.Pid) 'HIDL store PID changed after live proof'
  Need ($State.ExpectedDecision -cmatch '^ready:' -and (Get-R15PublicProp 'enable') -ceq '1' -and (Get-R15PublicProp 'decision') -ceq $State.ExpectedDecision) 'Reviewed public readiness was changed'
  $rs=@(Get-R15TaggedRows 'FlamePublicCodec2' 'public-final-ready'|Where-Object{$_.Pid -ceq $State.Process.Pid -and $_.Epoch -ge $State.Registered})
  Need (@($rs|Where-Object{$_.Message -cmatch '^FLAME_PUBLIC_C2_(?:FAILED|REVOKED)'}).Count -eq 0 -and @($rs|Where-Object{$_.Message -cmatch ('^FLAME_PUBLIC_C2_READY boot_ms=[0-9]+ process='+[regex]::Escape($State.Process.Token)+'$')}).Count -eq 1) 'Public service no longer has one live approved READY'
 }
}
function Get-R15PublicProp([string]$Suffix) {
 Need (@('enable','decision') -ccontains $Suffix) 'Unexpected public property'
 S ("getprop vendor.flame.venus.public."+$Suffix) ('public-prop-'+$Suffix)
}
function Set-R15PublicProp([string]$Suffix,[string]$Value) {
 Need (($Suffix -ceq 'enable' -and @('0','1') -ccontains $Value) -or ($Suffix -ceq 'decision' -and ($Value -ceq 'pending' -or $Value -cmatch '^ready:video(?:0|[1-9][0-9]{0,2}):[1-9][0-9]{0,9}:[1-9][0-9]{0,18}$'))) 'Unexpected public property operation'
 [void](S ("setprop vendor.flame.venus.public.$Suffix $Value") ('public-set-'+$Suffix))
 Need ((Get-R15PublicProp $Suffix) -ceq $Value) 'Public property write/readback failed'
}
function Initialize-R15Public {
 Step 'Check passive public Codec2 instance, exact release/context and ordinary proof app before any Venus module.'
 Same-Boot
 Check-Hash '/vendor/bin/hw/android.hardware.media.c2-default-service' '33da21f01e7cb983a0a65b2a50c824f26096f33ab2f32f6ce237d547a31f1adc'
 $transport=S 'getprop media.c2.hal.selection' 'public-framework-codec2-transport'
 Need (@('','hidl') -ccontains $transport) 'Framework explicitly selects a non-HIDL Codec2 transport; no Venus gate'
 $livePid=Get-R15HidlPid
 $p=Get-R15PublicProcess $livePid 'service'
 $dump=S 'lshal debug android.hardware.media.c2@1.0::IComponentStore/flame_venus' 'public-live-traits' 15
 Test-R15LiveStoreDump $dump
 Same-Boot
 Need ((Get-R15HidlPid) -ceq $livePid) 'HIDL instance PID changed across live traits'
 $p2=Get-R15PublicProcess $livePid 'service'
 Need ($p2.Token -ceq $p.Token) 'Public service PID/start epoch changed across live traits'
 $wall=S 'date +%s' 'public-live-admission-anchor'
 Need ($wall -cmatch '^[1-9][0-9]{8,17}$') 'Cannot anchor live service proof time'
 $state=[pscustomobject]@{Process=$p;Registered=[double]$wall}
 $script:R15ServiceLog=Start-R15TaggedLog 'FlamePublicCodec2' $livePid 'public-service-live'
 foreach($k in @('enable','decision')){
  $z=S ("getprop -Z vendor.flame.venus.public."+$k) ('public-property-context-'+$k)
  Need (@('u:object_r:vendor_default_prop:s0','u:object_r:public_vendor_default_prop:s0') -ccontains $z) ('Unreviewed existing property label: '+$k)
 }
 Need ((Get-R15PublicProp 'enable') -ceq '0' -and (Get-R15PublicProp 'decision') -ceq 'pending') 'Public service must be previously inert, not enabled/retried'
 # Same values only: no hardware activation. Verify existing root can write.
 Set-R15PublicProp 'enable' '0'
 Set-R15PublicProp 'decision' 'pending'
 $bad=@((Get-R15TaggedRows 'FlamePublicCodec2' 'public-inert-log')|Where-Object{$_.Pid -ceq $state.Process.Pid -and $_.Epoch -ge $state.Registered -and $_.Message -cmatch '^FLAME_PUBLIC_C2_(?:READY|FAILED|REVOKED)'})
 Need ($bad.Count -eq 0) 'Public service already attempted or failed; no retry'
 $apk=Join-Path $root 'Public/FlamePublicAvcProof.apk'
 $wanted='eb4f4d9e39194318a58a8adf5a5fe1d13e2450695682ca0d226b6221cf33ad88'
 Need ([string]$m.files.'Public/FlamePublicAvcProof.apk' -ceq $wanted) 'APK not pinned by reviewed candidate lock'
 Need ((Test-Path -LiteralPath $apk -PathType Leaf) -and (Get-FileHash -LiteralPath $apk -Algorithm SHA256).Hash.ToLowerInvariant() -ceq $wanted) 'Wrong local proof APK'
 $i=A @('install','-r',$apk) 'public-apk-install' 60
 Need ($i.Text -match '(?m)^Success\s*$') 'Proof APK install unverified'
 $package=S 'pm path org.flame.publiccodec' 'public-apk-path'
 $ap=[regex]::Match($package,'^package:(/data/app/[0-9A-Za-z_.~+=/-]+/base\.apk)$')
 Need ($ap.Success -and $ap.Groups[1].Value -notmatch '(?:^|/)\.\.(?:/|$)') 'Unexpected proof APK installation path'
 Check-Hash $ap.Groups[1].Value $wanted
 $idle=A @('shell','pidof org.flame.publiccodec') 'public-app-before-launch' 8 -Optional
 Need ($idle.Code -eq 1 -and [string]::IsNullOrWhiteSpace($idle.Text)) 'Proof app already running; no repeat test'
 Assert-R15PublicService $state
 $state
}
function Test-R15PublicAppRows([string[]]$Rows) {
 # Exact app messages after PID+session time filter. No trust in RESULT/content=match alone.
 $expected='RESULT status=PUBLIC_AVC_APP_OUTPUT_OK submitted=24 frames=24 matched=24 ts_matches=24 eos=1 stop=1 release=1 host_END_required=1'
 $discover=0;$caps=0;$frames=0;$pixels=0;$stopped=0;$released=0;$result=0;$u=0
 foreach($r in $Rows){
  if($r -cmatch '^RESULT'){
   Need ($r -ceq $expected -and $result -eq 0 -and $released -eq 1 -and $frames -eq 24 -and $pixels -eq 24) 'Public app failure, premature or duplicate result'
   $result++;continue
  }
  if($r -cmatch '^PUBLIC_CAPS '){Need ($caps -eq 0 -and $discover -eq 0) 'Duplicate/out-of-order public caps';$caps++;continue}
  if($r -cmatch '^PUBLIC_DISCOVERY'){
   $d=[regex]::Match($r,'^PUBLIC_DISCOVERY name=c2\.flame\.venus\.avc\.decoder canonical=c2\.flame\.venus\.avc\.decoder hardware=true software=false uid=([1-9][0-9]{0,9}) instances=1$')
   Need ($d.Success -and $discover -eq 0 -and $caps -eq 1 -and [long]$d.Groups[1].Value -ge 10000) 'Missing exact ordinary hardware discovery'
   $u=[long]$d.Groups[1].Value;$discover++;continue
  }
  if($r -cmatch '^PUBLIC_PIXELS'){
   $x=[regex]::Match($r,'^PUBLIC_PIXELS frame=(\d+) Y=\[(\d+), (\d+), (\d+), (\d+)\] U=(\d+) V=(\d+) row=(\d+),(\d+),(\d+) col=(\d+),(\d+),(\d+) content=match$')
   Need ($x.Success -and $discover -eq 1 -and $stopped -eq 0 -and $pixels -eq $frames -and $pixels -lt 24 -and [int]$x.Groups[1].Value -eq $pixels) 'Missing, duplicate or unordered actual pixel row'
   $n=$pixels;$y=@((24+7*$n),(205-5*$n),(40+(13*$n)%168),(48+(17*$n)%160))
   for($j=0;$j -lt 4;$j++){ $v=[int]$x.Groups[$j+2].Value;Need ($v -ge 0 -and $v -le 255 -and [math]::Abs($v-$y[$j]) -le 6) 'Actual luma value outside fixture tolerance' }
   $u0=[int]$x.Groups[6].Value;$v0=[int]$x.Groups[7].Value
   Need ($u0 -le 255 -and $v0 -le 255 -and [math]::Abs($u0-(90+(3*$n)%60)) -le 6 -and [math]::Abs($v0-(145+(5*$n)%60)) -le 6) 'Actual chroma value outside fixture tolerance'
   $rs=@([int]$x.Groups[8].Value,[int]$x.Groups[9].Value,[int]$x.Groups[10].Value);$cs=@([int]$x.Groups[11].Value,[int]$x.Groups[12].Value,[int]$x.Groups[13].Value)
   Need ($cs[0] -eq 1 -and @(1,2) -contains $cs[1] -and @(1,2) -contains $cs[2] -and $rs[0] -ge 320 -and $rs[1] -gt 159*$cs[1] -and $rs[2] -gt 159*$cs[2]) 'Unexpected actual image plane strides'
   $pixels++;continue
  }
  if($r -cmatch '^PUBLIC_FRAME'){
   $x=[regex]::Match($r,'^PUBLIC_FRAME n=(\d+) pts_us=(\d+) content=match timestamp=match$')
   Need ($x.Success -and $discover -eq 1 -and $stopped -eq 0 -and $frames -lt 24 -and $pixels -eq $frames+1 -and [int]$x.Groups[1].Value -eq $frames -and [long]$x.Groups[2].Value -eq (1000000+125000*$frames)) 'Actual frame number, PTS or pixel pairing mismatch'
   $frames++;continue
  }
  if($r -cmatch '^PUBLIC_STOP'){Need ($r -ceq 'PUBLIC_STOP rc=0' -and $stopped -eq 0 -and $frames -eq 24 -and $pixels -eq 24) 'Public codec stop missing/failed/duplicated';$stopped++;continue}
  if($r -cmatch '^PUBLIC_RELEASE'){Need ($r -ceq 'PUBLIC_RELEASE rc=0' -and $stopped -eq 1 -and $released -eq 0) 'Public codec release missing/failed/duplicated';$released++;continue}
 }
 Need ($caps -eq 1 -and $discover -eq 1 -and $frames -eq 24 -and $pixels -eq 24 -and $stopped -eq 1 -and $released -eq 1 -and $result -eq 1) 'Public app full frame/PTS/pixels/EOS/stop/release proof incomplete'
 [pscustomobject]@{Status='PUBLIC_AVC_APP_OUTPUT_OK';Uid=$u;Frames=24;Pixels=24;Matched=24;TimestampMatches=24;Eos=1;Stop=1;Release=1}
}
function Invoke-R15Public($State,[string]$Node) {
 Need ($Node -cmatch '^(?:/dev/)?video(?:0|[1-9][0-9]{0,2})$') 'Unverified public decoder node'
 $Node=$Node -creplace '^/dev/',''
 Assert-R15PublicService $State
 Healthy
 Need-Awake 'before-public-codec2'
 Need ((Get-R15PublicProp 'enable') -ceq '0' -and (Get-R15PublicProp 'decision') -ceq 'pending') 'Public attempt already activated; no retry'
 Need ((S 'cat /sys/module/venus_dec/parameters/flame_android_c2' 'public-decoder-flag') -ceq 'Y') 'Public physical module mode not confirmed'
 $v=S ("ls -lZ /dev/"+$Node) 'public-video-label'
 # Exact actual R14 video node ownership/mode; service's real camera DAC group checked separately.
 Need ($v -cmatch ('^crw-rw----\s+\d+\s+system\s+camera\s+u:object_r:video_device:s0\s+81,\s*\d+\s+[^\r\n]+/dev/'+$Node+'$')) 'Public video node label/DAC not proven'
 $decision='ready:'+$Node+':'+$State.Process.Token
 Set-R15PublicProp 'enable' '1'
 Assert-R15PublicService $State
 Set-R15PublicProp 'decision' $decision
 $State|Add-Member NoteProperty ExpectedDecision $decision
 $wait=[Diagnostics.Stopwatch]::StartNew()
 $ready=$false
 while($wait.Elapsed.TotalSeconds -lt 25){
  Assert-R15PublicService $State
  Need ((Get-R15PublicProp 'enable') -ceq '1' -and (Get-R15PublicProp 'decision') -ceq $decision) 'Public opt-in/readback changed'
  $rs=@(Get-R15TaggedRows 'FlamePublicCodec2' 'public-readiness'|Where-Object{$_.Pid -ceq $State.Process.Pid -and $_.Epoch -ge $State.Registered})
  Need (@($rs|Where-Object{$_.Message -cmatch '^FLAME_PUBLIC_C2_(?:FAILED|REVOKED)'}).Count -eq 0) 'Public service explicit failure/revocation'
  $ok=@($rs|Where-Object{$_.Message -cmatch ('^FLAME_PUBLIC_C2_READY boot_ms=[0-9]+ process='+[regex]::Escape($State.Process.Token)+'$')})
  Need ($ok.Count -le 1) 'Duplicate public readiness'
  if($ok.Count -eq 1){$ready=$true;break}
  Start-Sleep -Milliseconds 300
 }
 Need $ready 'No real public service READY in bounded interval'
 Healthy;Check-Alerts 'public-ready'
 Request-R16SensorStage $sg 'after-public-enable'
 Request-R16SensorStage $sg 'before-public-app'
 Assert-R15PublicService $State -RequireReady
 Need-Awake 'at-public-app-launch'
 Check-Alerts 'immediately-before-public-app'
 $before=Kernel-LastStamp (S 'dmesg' 'before-public-app-kernel' 10)
 Need ($before -ge 0 -and $live.Host.Alive) 'Cannot anchor actual hardware END evidence'
 $prior=@(Native-EndRows $lastKernelText $start)
 Need ($null -ne $nativeResult -and $nativeResult.status -ceq 'PASS_NATIVE_R16_AVC_24' -and $nativeResult.actual_end_count -eq 1 -and $prior.Count -eq 1 -and @(Native-EndRows $lastKernelText ([double]$nativeResult.anchor)).Count -eq 1) 'Expected exactly one reviewed native decoder END before separate public app attempt'
 $wall=S 'date +%s' 'public-app-launch-anchor'
 Need ($wall -cmatch '^[1-9][0-9]{8,17}$') 'Cannot anchor ordinary app log time'
 $epoch=[double]$wall
 $idle=A @('shell','pidof org.flame.publiccodec') 'public-app-still-idle' 8 -Optional
 Need ($idle.Code -eq 1 -and [string]::IsNullOrWhiteSpace($idle.Text)) 'Proof app started prematurely'
 Step 'Public AVC ready. Opening ordinary test app. Wait for the next prompt before tapping; keep screen ON and unlocked.'
 $launch=S 'am start -W -n org.flame.publiccodec/.MainActivity' 'public-app-launch' 20
 Need ($launch -match '(?m)^Status:\s+ok\s*$' -and $launch -notmatch '(?im)^Error:') 'Ordinary app launch failed'
 $appId=S 'pidof org.flame.publiccodec' 'public-app-pid'
 $app=Get-R15PublicProcess $appId 'app'
 $pkgUid=S 'pm list packages -U org.flame.publiccodec' 'public-app-package-uid'
 Need ($pkgUid -ceq ('package:org.flame.publiccodec uid:'+[string]$app.Uid)) 'Ordinary app process UID does not match installed package'
 $script:R15AppLog=Start-R15TaggedLog 'FlamePublicProof' $app.Pid 'public-app-live'
 Step 'Tap "Test explicit Flame AVC once" now. One time only.'
 $clock=[Diagnostics.Stopwatch]::StartNew();$done=$false;$rows=@();$lastAlert=0.0
 while($clock.Elapsed.TotalSeconds -lt 100){
  Same-Boot
  Need ((Get-R15PublicProp 'enable') -ceq '1' -and (Get-R15PublicProp 'decision') -ceq $decision) 'Public readiness was withdrawn'
  $nowApp=Get-R15PublicProcess $app.Pid 'app'
  Need ($nowApp.Token -ceq $app.Token -and $nowApp.Uid -eq $app.Uid) 'Proof app process changed; no retry'
  $srv=Get-R15PublicProcess $State.Process.Pid 'service'
  Need ($srv.Token -ceq $State.Process.Token) 'Public service process changed during app'
  Need ($live.Host.Alive -and $sg.Job.Alive) 'Continuous kernel or SSC collector exited'
  if(($clock.Elapsed.TotalSeconds-$lastAlert) -ge 7.0){Healthy;Check-Alerts 'public-app-running';$lastAlert=$clock.Elapsed.TotalSeconds}
  $rows=@(Get-R15TaggedRows 'FlamePublicProof' 'public-app-log'|Where-Object{$_.Pid -ceq $app.Pid -and $_.Epoch -ge $epoch}|ForEach-Object{$_.Message})
  if(@($rows|Where-Object{$_ -cmatch '^RESULT'}).Count -gt 0){$done=$true;break}
  Start-Sleep -Milliseconds 600
 }
 $rows|Set-Content -LiteralPath (Join-Path $run 'public-app-rows.txt') -Encoding UTF8
 Need $done 'Ordinary app no terminal result within bounded window; no retry'
 $proof=Test-R15PublicAppRows $rows
 Need ($proof.Uid -eq $app.Uid) 'Public report UID differs from actual app process'
 Assert-R15PublicService $State
 $sameApp=Get-R15PublicProcess $app.Pid 'app'
 Need ($sameApp.Token -ceq $app.Token) 'App epoch changed after output'
 Healthy
 Check-Alerts 'public-app-END'
 $ends=@(Native-EndRows $lastKernelText $before)
 $ends|Set-Content -LiteralPath (Join-Path $run 'public-end-ack.txt') -Encoding UTF8
 Need ($ends.Count -eq 1) 'Unique actual public hardware HFI END not proven'
 Need ((S 'cat /sys/bus/platform/devices/aa00000.video-codec/flame_status' 'public-final-physical-core') -ceq 'HFI_READY_UNVERIFIED_FRAME profile=456') 'Public hardware physical core readiness lost'
 $rs=@(Get-R15TaggedRows 'FlamePublicCodec2' 'public-final-service-log'|Where-Object{$_.Pid -ceq $State.Process.Pid -and $_.Epoch -ge $State.Registered})
 Need (@($rs|Where-Object{$_.Message -cmatch '^FLAME_PUBLIC_C2_(?:FAILED|REVOKED)'}).Count -eq 0) 'Public service failure/revocation during actual app'
 $proof|Add-Member NoteProperty ServiceToken $State.Process.Token
 $proof|Add-Member NoteProperty AppToken $app.Token
 $proof|Add-Member NoteProperty EndCount 1
 $proof|Add-Member NoteProperty EndAnchor $before
 $proof|Add-Member NoteProperty anchor $before
 $proof|Add-Member NoteProperty end_count 1
 $proof|ConvertTo-Json -Depth 4|Set-Content -LiteralPath (Join-Path $run 'public-proof.json') -Encoding UTF8
 Step 'Ordinary app: 24 actual checked AVC frames, PTS, EOS, stop/release and unique physical HFI END. Narrow tested envelope only.'
 $proof
}
