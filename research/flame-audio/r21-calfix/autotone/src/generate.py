from pathlib import Path
import hashlib,sys
p=Path(sys.argv[1])
s=p.read_text(encoding='utf-8-sig')
def replace(start,end,v):
 global s
 i=s.index(start);j=s.index(end,i+len(start));s=s[:i]+v+s[j:]
def sub(a,b):
 global s
 assert s.count(a)==1,a
 s=s.replace(a,b)
s='\n'.join(l.replace(' app=(69936|69940)',' app=(69936|69940) rx=(513|514)') if 'Flame normal ADM OPEN/' in l else l for l in s.split('\n'))
sub('app=(69936|69940)|Flame protected paired amp unmute','app=(69936|69940) rx=(513|514)|Flame protected paired amp unmute')
replace('    $media=R21-MarkerMatches','    if (!$paired)',"""    $paired=Get-MediaProof $proof $asm $adm
""")
sub('    if ($unmute.Count -gt 0) {',"""    if ($paired -and $unmute.Count -gt 0) {
        $expected=if ($paired -eq '514') {'Flame SAFE 514'} else {'Flame protected paired'}
        foreach($entry in $unmute){if(!$entry.Value.Contains($expected)){throw 'Actual ADM route and amplifier evidence disagree.'}}
        Mark ("R21_CYCLE_{0}_RX={1}" -f $Cycle,$paired)
    }
    if ($unmute.Count -gt 0) {""")
replace('    $item=if ($Cycle','    $script:quietPlayback=$true',"""    Assert-TonePackage
    $script:token=[guid]::NewGuid().ToString('N')
""")
replace('    Write-Host ("PLAYBACK','    $timer=[Diagnostics.Stopwatch]',"""    Write-Host ("自动试音 {0}/2，手机保持解锁，异常请立即点停止试音。" -f $Cycle) -ForegroundColor Green
    $command="am start --user 0 -n org.flame.r21.audiocheck/.Probe --ei cycle $Cycle --es token "+$script:token
    $launch=Phone 'one ordinary AudioTrack activity' $command 8 -Required
    if ($launch.Out -match 'Error|Exception|denied|Warning:'){throw 'Activity did not start cleanly.'}
    $done=$false
    $snapshot=$false
""")
replace('        if (!$reminded','        $proof=R21-PlaybackPhaseProof',"""        if (!$snapshot) {
            $snapshot=$true
            [void](Phone 'AudioFlinger aggregate only' 'dumpsys -t 2 media.audio_flinger 2>/dev/null | awk \'/Output thread/{n++} /[Ss]tandby: (no|false|0)/{a++} /[Tt]rack[s]? of which/{t++} END{print "AF_OUTPUT_HEADERS=" n+0; print "AF_NONSTANDBY_HEADERS=" a+0; print "AF_TRACK_HEADERS=" t+0}\'' 5)
        }
        if (!$done) {
            $stats=Read-Tone
            if ($stats -match ' done=([0-9]+)') {
                $result=$Matches[1]
                if ($result -ne '0'){
                    if ($result -eq '1'){throw '手机锁屏、通话、静音或音量不在低档。未完成试音。'}
                    throw ("AudioTrack stopped at stage "+$result)
                }
                if (!$stats.Contains("begin=$Cycle") -or !$stats.Contains("frames=384000")){throw 'Incomplete AudioTrack proof.'}
                $done=$true
                Write-Host '试音已结束，正在检查功放关闭及 DSP 退出。'
            } elseif ($timer.Elapsed.TotalSeconds -gt 18) {throw 'AudioTrack completion not confirmed. No retry.'}
        }
""".replace("awk '","awk ''").replace("}'' 5)","}''' 5)"))
sub('        if ($proof) {','        if ($proof -and $done) {')
sub('    R21-MatchingProof\n    Start-Live',"""    R21-MatchingProof
    Install-Tone
    Start-Live""")
sub('    try {Stop-NativeLive}',"""    if ($script:toneInstalled) {
        try { if ($script:token) {[void](Read-Tone)} } catch {Mark 'Counters unavailable'}
        try {Stop-Tone} catch {$script:exitCode=1;Mark 'Test app cleanup incomplete. Check Flame 试音 in Settings.'}
    }
    try {Stop-NativeLive}""")
sub('function R21-PlaybackPhaseProof',Path('src/auto.ps1').read_text().replace('APK_HASH',hashlib.sha256(Path('FlameTone.apk').read_bytes()).hexdigest())+'\nfunction R21-PlaybackPhaseProof')
Path('Test-Auto.ps1').write_bytes(s.replace('\n','\r\n').encode('utf-8-sig'))
sub('    $phaseStart=$before.Length','    $phaseStart=$before.Length\n    $script:rawStart=$phaseStart\n    $script:halStart=(Read-NativeCurrent).Length')
sub("    Write-Host ('Share safe observation report only: '+$report)","    try {Show-ToneResult} catch {Write-Host '摘要不可用'}\n    Write-Host ('本地报告 '+$report)")
s='\n'.join(l for l in s.split('\n') if 'Share safe allowlisted' not in l)
Path('Test-Auto.ps1').write_bytes(s.replace('\n','\r\n').encode('utf-8-sig'))
