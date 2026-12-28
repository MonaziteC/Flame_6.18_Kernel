$script:toneInstalled=$false
$script:toneHash='APK_HASH'
$script:tonePkg='org.flame.r21.audiocheck'
function Assert-TonePackage {
    Same-Phone
    $item=Scalar 'test APK identity' 'pm path --user 0 org.flame.r21.audiocheck'
    if ($item -cnotmatch '^package:(/data/app/[a-zA-Z0-9=_~./+-]+/base[.]apk)$') {throw 'Test APK not uniquely identified.'}
    $path=$Matches[1]
    $sum=Scalar 'test APK digest' ("sha256sum '"+$path+"'")
    if (($sum -split ' ')[0] -ne $script:toneHash) {throw 'APK changed. Do not run or remove.'}
}
function Install-Tone {
    $apk=Join-Path $PSScriptRoot 'FlameTone.apk'
    if ((Get-FileHash -Algorithm SHA256 -LiteralPath $apk).Hash -ne $script:toneHash) {throw 'Bad test APK digest'}
    if ((Scalar 'user' 'am get-current-user') -ne '0'){throw 'Owner profile required.'}
    $exists=Phone 'check test package' 'pm list packages -u org.flame.r21.audiocheck' 10 -Required
    if ($exists.Out.Trim()) {throw 'Existing test package detected. No replacement.'}
    $install=Adb -Arguments @('-s',$Serial,'install','-R','--user','0',$apk) -Seconds 45 -Required
    if ($install.Out -notmatch '(?m)^Success\s*$') {throw 'Test APK installation failed'}
    $script:toneInstalled=$true
    Assert-TonePackage
}
function Read-Tone {
    $query='logcat -b main -d -v raw -s FlameAuto:I 2>/dev/null | grep -E "^'+$script:token+' (begin|volume|max|state|play|head|written|route|writeError|frames|exception|done)=-?[0-9]+$" || true'
    $r=Phone 'AudioTrack counters only' $query 5 -Required
    return $r.Out
}
function Stop-Tone {
    if (!$script:toneInstalled) {return}
    Assert-TonePackage
    [void](Phone 'stop only test app' 'am force-stop --user 0 org.flame.r21.audiocheck' 10 -Required)
    [void](Adb -Arguments @('-s',$Serial,'uninstall',$script:tonePkg) -Seconds 25 -Required)
    $script:toneInstalled=$false
}
function Get-MediaProof($proof,$asm,$adm) {
    foreach($a in $asm){foreach($d in $adm){
        if ($a.Index -ge $d.Index -or $a.Groups[1].Value -cne $d.Groups[1].Value -or $a.Groups[2].Value -cne $d.Groups[2].Value -or $a.Groups[3].Value -cne $d.Groups[3].Value) {continue}
        $beforeAsm=$proof.Substring(0,$a.Index)
        $app=$a.Groups[3].Value
        $admSource=R21-MarkerMatches $beforeAsm ("Flame normal media source app=$app type=(?:9|11) captured mask=0x3")
        $asmSource=R21-MarkerMatches $beforeAsm ("Flame normal media source app=$app type=(?:13|15) captured mask=0xc")
        if ($admSource.Count -gt 0 -and $asmSource.Count -gt 0) {return $d.Groups[4].Value}
    }}
    return ''
}
function Show-ToneResult {
    if (!$script:token) {return}
    $log=Get-Content -Raw -LiteralPath $report
    $raw=if(Test-Path -LiteralPath $liveOut){[IO.File]::ReadAllText($liveOut)}else{''}
    $hal=if(Test-Path -LiteralPath $nativeOut){[IO.File]::ReadAllText($nativeOut)}else{''}
    $raw=([string]$raw).Substring([Math]::Min([int]$script:rawStart,([string]$raw).Length))
    $hal=([string]$hal).Substring([Math]::Min([int]$script:halStart,([string]$hal).Length))
    $tag=$script:token+' '
    $result=if ($log -notmatch ($tag+'begin=')) {'未确认测试应用开始运行'}
    elseif ($log -match ($tag+'done=1\b')) {'未通过屏幕、音量或通话状态检查'}
    elseif ($log -notmatch ($tag+'state=1\b')) {'未确认 AudioTrack 初始化'}
    elseif ($log -notmatch ($tag+'play=3\b')) {'未确认 AudioTrack 已进入播放状态'}
    elseif ($hal -match 'real playback write refused ret=(-[0-9]+)') {'HAL 拒绝写入 '+$Matches[1]}
    elseif ($hal -notmatch 'playback (first-write|start |first-pcm-submit)') {'未捕获 HAL 播放写入'}
    elseif ($raw -notmatch 'AFE RX source verified') {'未确认 RX 校准来源'}
    elseif ($raw -notmatch 'per-unit original Cirrus source accepted') {'未确认 Cirrus 本机校准'}
    elseif ($raw -notmatch 'AFE TX source verified') {'未确认 VI 反馈通道校准'}
    elseif ($raw -notmatch 'normal ASM OPEN/FORMAT/PP ACK') {'未确认 ASM 开流'}
    elseif ($raw -notmatch 'normal ADM OPEN/MATRIX/PP ACK') {'未确认 ADM 路由'}
    elseif ($raw -notmatch 'unmute readback PASS|right on left off dual VI readback PASS') {'未确认功放解锁'}
    elseif ($raw -notmatch 'clean standby retired') {'未确认安全退场'}
    else {'已观察到播放及退场，是否听到声音以人工确认为准'}
    Mark ("本轮观察摘要（缺失记录不等于故障原因） "+$result)
}
