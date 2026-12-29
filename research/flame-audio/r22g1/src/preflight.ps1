function Confirm-ToneLevels {
    $script:token=[guid]::NewGuid().ToString('N')
    try {
        Write-Host '请看手机，在音量面板把媒体和铃声各调到一格，保持解锁和响铃模式。通过后自动继续。' -ForegroundColor Green
        $launch=Phone 'silent volume preflight' ('am start --user 0 -n org.flame.r21.audiocheck/.Probe --ei cycle 3 --es token '+$script:token) 8 -Required
        if ($launch.Out -match 'Error|Exception|denied|Warning:'){throw 'Preflight launch failed.'}
        $watch=[Diagnostics.Stopwatch]::StartNew()
        while($watch.Elapsed.TotalSeconds -lt 100) {
            Start-Sleep -Milliseconds 1000
            $stats=Read-Tone
            if ($stats -match ' done=(-?[0-9]+)') {
                if ($Matches[1] -cne '0' -or $stats -notmatch ' begin=3\b') {throw '音量预检取消或未通过，未重启音频服务。'}
                foreach($pair in @('volume,max','ring,ringMax')){
                    $keys=$pair.Split(',')
                    if ($stats -notmatch (' '+$keys[0]+'=(\d+)\b')){throw 'Missing volume.'}
                    $v=[int]$Matches[1]
                    if ($stats -notmatch (' '+$keys[1]+'=(\d+)\b')){throw 'Missing maximum.'}
                    $max=[int]$Matches[1]
                    if ($max -lt 1 -or $v -lt 1 -or $v -gt [Math]::Max(1.0,[Math]::Floor($max/3.0))){throw 'Volume outside guard.'}
                    Mark ("R22g1 "+$keys[0]+"="+$v+"/"+$max)
                }
                Mark 'R22g1_PREFLIGHT_OK=1'
                return
            }
        }
        throw '音量预检超时，未重启音频服务。'
    } finally {$script:token=$null}
}
