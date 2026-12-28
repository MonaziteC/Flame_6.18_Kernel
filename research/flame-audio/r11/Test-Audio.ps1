# Windows PowerShell 5.1. Explicit opt-in for temporary adb root after mixer failure.
[CmdletBinding()]
param()
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$report = Join-Path $PSScriptRoot ("Flame-R11-" + (Get-Date -Format 'yyyyMMdd-HHmmss') + ".txt")
$script:ready = $false
$script:restore = $false
$script:serial = ''
$script:exitCode = 1
function Write-Report([string]$Line) {
    Add-Content -LiteralPath $report -Value $Line -Encoding UTF8
    Write-Host $Line
}
function Invoke-Bridge([string]$ArgLine, [int]$Seconds=12, [switch]$Optional) {
    $info = New-Object System.Diagnostics.ProcessStartInfo
    $info.FileName = $script:adb
    $info.WorkingDirectory = $PSScriptRoot
    $info.Arguments = $ArgLine
    $info.UseShellExecute = $false
    $info.RedirectStandardOutput = $true
    $info.RedirectStandardError = $true
    $p = [System.Diagnostics.Process]::Start($info)
    try {
        $o = $p.StandardOutput.ReadToEndAsync()
        $e = $p.StandardError.ReadToEndAsync()
        if (-not $p.WaitForExit(1000 * $Seconds)) {
            $p.Kill()
            throw 'ADB 超时，本轮停止。不要重复触发未确认的事务。'
        }
        $stdout = $o.Result.Trim()
        $stderr = $e.Result.Trim()
        if ($p.ExitCode -ne 0) {
            if (!$Optional) { throw "ADB 返回 $($p.ExitCode)。$stderr $stdout" }
            if ($stderr) { Write-Report ("ADB " + $stderr) }
        }
        return $stdout
    } finally { $p.Dispose() }
}
function Read-Phone([string]$Command,[int]$Seconds=12,[switch]$Optional) {
    if ($Command.Contains('"')) { throw 'Invalid remote command' }
    $line = '-s ' + $script:serial + ' shell "' + $Command + '"'
    return Invoke-Bridge -ArgLine $line -Seconds $Seconds -Optional:$Optional
}
function Read-ValuePart([string]$Text,[string]$Label) {
    $pattern = '(?i)^' + [regex]::Escape($Label) + '\s*:\s*'
    $body = $Text.Trim() -replace $pattern,''
    return ($body -replace '(?i)\s*\(\s*(?:ds)?range\s+-?\d+\s*->\s*-?\d+\s*\)\s*$','').Trim()
}
function Convert-MediaStatus([string]$Text) {
    $data = Read-ValuePart $Text 'Flame Media Result'
    if ($data -notmatch '^11(?:[ \t]+[0-9]+){12}$') { throw '媒体结果格式异常，需要版本 11 和其余 12 项。' }
    return @($data -split '\s+' | ForEach-Object { [int]$_ })
}
function Read-MediaStatus {
    $raw = Read-Phone "tinymix -D $script:card 'Flame Media Result'"
    Write-Report ("Result " + $raw)
    return Convert-MediaStatus $raw
}
$stages = @(
    '未启动','声卡绑定','mixer_paths','audio_io_policy','audio_platform_info',
    'Global 读取','Speaker 读取','校准表校验','同一 APR 路由','PCM 空闲检查',
    'Instance ID','双功放身份与故障检查','双功放关闭回读','CORE 全局拓扑',
    'AFE RX 拓扑','AFE RX 校准','AFE TX 拓扑','AFE TX 校准',
    'ASM 独占会话','ASM 打开','ASM PCM 格式','ASM 536 字节',
    'ADM 打开','ADM 矩阵路由','ADM 4164 字节','ASM 关闭','ADM 关闭',
    '末次 CORE 校验','功放关闭回读','静音事务完成','CORE 缓冲区',
    'ASM 缓冲区','ADM 缓冲区','CORE 拓扑文件核验','CORE DMA 分配与 SID','CORE 映射','CORE 注册','CORE 解除映射'
)
try {
    Write-Report ('Pixel 4 / V29r8 R11 / muted media ' + (Get-Date -Format o))
    $script:adb = (Get-Command adb.exe -CommandType Application -ErrorAction Stop).Source
    $listing = Invoke-Bridge 'devices'
    $rows = @(($listing -split '\r?\n') | Where-Object { $_.Trim() -ne '' -and $_ -notmatch '^List of devices' })
    if ($rows.Count -ne 1 -or $rows[0] -notmatch '^([a-zA-Z0-9._:-]+)\s+device\s*$') {
        throw '请只连接一台已授权 ADB 的 Pixel 4，解锁屏幕并确认 USB 调试。'
    }
    $script:serial = $Matches[1]
    $device = Read-Phone 'getprop ro.product.device'
    $slot = Read-Phone 'getprop ro.boot.slot_suffix'
    $kernel = Read-Phone 'uname -r'
    $policy = Read-Phone 'getenforce'
    $done = Read-Phone 'getprop sys.boot_completed'
    Write-Report "device=$device slot=$slot kernel=$kernel SELinux=$policy boot=$done"
    if ($device -cne 'flame' -or $slot -cne '_b' -or $kernel -cne '6.18.39-4k-g3dd93d5f1d92-dirty' -or $policy -cne 'Enforcing' -or $done -ne '1') {
        throw '设备、槽位、内核、SELinux 或系统启动状态不匹配。未写入任何控制。'
    }
    $script:ready = $true
    $uidNow = Read-Phone 'id -u'
    $debuggable = Read-Phone 'getprop ro.debuggable' 8 -Optional
    Write-Report "uid=$uidNow debuggable=$debuggable"
    # The physical card was card 0 in the last working capture. Only accept
    # the R11 private result vector. Do not rely on /proc/asound visibility.
    function Find-Target {
        $nodes = Read-Phone 'ls -d /dev/snd/controlC* 2>/dev/null' 8 -Optional
        $ids = @(0) + @([regex]::Matches($nodes,'controlC([0-9]+)') | ForEach-Object { [int]$_.Groups[1].Value })
        $found = @()
        foreach ($n in @($ids | Sort-Object -Unique)) {
            if ($n -gt 31) { continue }
            $script:card = $n
            try {
                $probe = @(Read-MediaStatus)
                $found += $n
            } catch { Write-Report ("controlC$n " + $_.Exception.Message) }
        }
        if ($found.Count -gt 1) { throw '发现多张带 媒体控件的声卡，停止。' }
        if (!$found.Count) { return $false }
        $script:card = $found[0]
        return $true
    }
    if (!(Find-Target)) {
        Write-Report (Read-Phone 'ls -lZ /dev/snd/controlC*' 8 -Optional)
        if ($uidNow -ne '2000') {
            throw '无法读取 媒体控件。请返回日志，检查声卡绑定与权限。'
        }
        Write-Host '当前 ADB 读不到控件。可尝试临时重启 adbd 为 root，期间已授权的 ADB 主机有 root 权限。只在可信电脑上使用。'
        Write-Host '测试结束尝试执行 adb unroot。请保持连接，不要关闭窗口。'
        $ans = Read-Host '允许临时 adb root 请键入 YES，其他输入退出'
        if ($ans -cne 'YES') { throw '未启用临时调试权限。' }
        $script:restore = $true
        Write-Report 'Requesting adb root'
        $reply = Invoke-Bridge "-s $script:serial root" 15 -Optional
        Write-Report ("adb root " + ([string]$reply).Replace($script:serial,'[device]'))
        Start-Sleep -Seconds 3
        [void](Invoke-Bridge "-s $script:serial wait-for-device" 25)
        $newUid = Read-Phone 'id -u'
        Write-Report "After reconnect uid=$newUid"
        if ($newUid -eq '2000') {
            $script:restore = $false
            throw 'adb root 后仍为 shell，未触发 DSP。请查看上方 adbd 返回。'
        }
        if ($newUid -ne '0' -or (Read-Phone 'getenforce') -ne 'Enforcing' -or
            (Read-Phone 'getprop ro.product.device') -ne 'flame' -or (Read-Phone 'getprop ro.boot.slot_suffix') -ne '_b' -or
            (Read-Phone 'uname -r') -ne $kernel -or (Read-Phone 'getprop sys.boot_completed') -ne '1') {
            throw '重连后身份或系统状态校验失败。'
        }
        Write-Report 'uid=0 SELinux=Enforcing'
        if (!(Find-Target)) {
            Start-Sleep -Seconds 4
            if (!(Find-Target)) { throw 'UID 0 下仍读不到 媒体控件，继续采集声卡注册、ADSP 和功放日志。' }
        }
    }
    Write-Report ("card=" + $script:card)
    $before = @(Read-MediaStatus)
    if ($before[11] -ne 0 -or $before[12] -ne 0) { throw "绑定错误 $($before[11]) 或本次启动已停止测试 $($before[12])。" }
    if ($before[3] -eq 29 -and $before[2] -eq 2) { throw '本轮已完成两个模式，请直接保留上一份日志。' }
    $last = [int]$before[1]
    $pressed = Read-Phone "tinymix -D $script:card 'Instance ID Support' 1" 12 -Optional
    if ($pressed) { Write-Report $pressed }
    $iid = Read-Phone "tinymix -D $script:card 'Instance ID Support'"
    Write-Report $iid
    if ((Read-ValuePart $iid 'Instance ID Support') -notmatch '(?i)^(on|1|true)$') { throw 'Instance ID 没有开启。请先停止媒体播放和通话。' }
    foreach ($mode in @(1,2)) {
        $bits = if ($mode -eq 1) { 16 } else { 24 }
        $session = if ($mode -eq 1) { 5 } else { 1 }
        Write-Report "Testing mode=$mode bits=$bits session=$session"
        $msg = Read-Phone "tinymix -D $script:card 'Flame Media Command' $mode" 55 -Optional
        if ($msg) { Write-Report $msg }
        $v = @(Read-MediaStatus)
        if ($v[1] -ne ($last + 1) -or $v[2] -ne $mode) { throw '没有收到本轮的新结果。请检查 tinymix 权限或其他测试进程。' }
        $last = $v[1]
        $step = $v[3]
        if ($step -lt 0 -or $step -ge $stages.Count) { throw '未知的测试步骤。' }
        Write-Report ("步骤 {0} {1}  errno={2}  flags=0x{3:X}  ASM close={4}  ADM close={5}  gate={6}" -f $step,$stages[$step],$v[4],$v[6],$v[7],$v[8],$v[9])
        if ($step -eq 9 -and $v[4] -eq 16) { throw 'PCM 正忙。停止媒体播放和通话，等 30 秒后可再运行 02-Test.cmd。' }
        if ($step -ne 29 -or $v[4] -ne 0 -or $v[5] -ne $bits -or $v[6] -notin @(1023,2041) -or $v[7] -or $v[8] -or $v[9] -ne 2 -or $v[10] -ne $session -or $v[11] -or $v[12]) {
            throw '本轮未通过，后续测试已停止。请保留日志。'
        }
        Write-Report "PASS mode=$mode ($bits-bit), output closed"
    }
    Write-Report 'PASS 两路静音测试完成。未测试出声或扬声器的实际反馈。'
    $script:exitCode = 0
} catch {
    $errText = $_.Exception.Message
    if ($script:serial) { $errText = $errText.Replace($script:serial,'[device]') }
    Write-Report ('STOP ' + $errText)
} finally {
    if ($script:ready) {
        foreach ($q in @(
            "logcat -b all -d -s audio_hw_primary:* audio_hw_utils:* platform:* audio_hw_extn:* audio_hw_spkr_prot:* | grep -Ei 'snd.card|sound.card|mixer_paths|audio_platform_info|spkr_prot|acdb|open.*pcm' | tail -n 35",
            "dumpsys media.audio_flinger | grep -Ei 'HAL output buffer|HAL format|HAL sample rate|Primary Output|output thread|standby:|devices:.*speaker' | head -n 30",
            'ls -d /proc/device-tree/soc@0/remoteproc@17300000/glink-edge/apr/service@4/dais/dai@39',

            "getprop init.svc.vendor.vibrator.cs40l25",
            "service check android.hardware.vibrator.IVibrator/default",
            "ls -lZ /sys/class/leds/vibrator/activate /sys/class/leds/vibrator/device/fw_rev /sys/class/leds/vibrator/device/vibe_state",
            "sha256sum /vendor/etc/mixer_paths_iaxxx_flame.xml /vendor/etc/audio_io_policy.conf /vendor/etc/audio_platform_info_iaxxx_flame.xml /vendor/etc/acdbdata/OEM/sm8150-iaxxx-flame-snd-card/Global_cal.acdb /vendor/etc/acdbdata/OEM/sm8150-iaxxx-flame-snd-card/Speaker_cal.acdb",
            "logcat -b all -d -t 1800 | grep -Ei 'vendor.vibrator.cs40l25|vibrator-service.cs40l25|cs40l2x|avc: denied.*(acdb|mixer_paths|vibrator)' | tail -n 18",
            'getprop init.svc.vendor.audio-hal',
            'getprop init.svc.audioserver',
            'id -u',
            'cat /sys/module/snd_soc_sm8250/parameters/flame_r9_stage',
            'cat /sys/module/snd_soc_sm8250/parameters/flame_r9_errno',
            'ls -ld /sys/bus/i2c/devices/4-0040/driver /sys/bus/i2c/devices/4-0041/driver /sys/bus/i2c/devices/4-0043/driver',
            'ls -ld /sys/bus/platform/devices/*dais*/driver /sys/bus/platform/devices/*routing*/driver',
            'ls -ld /sys/class/sound/pcmC*D13p /sys/class/sound/pcmC*D0p',
            'ls -ldZ /dev/snd /dev/snd/controlC* /sys/class/sound/card* /sys/class/sound/controlC*',
            'cat /proc/asound/cards',
            'cat /proc/asound/pcm',
            'ls -ld /sys/bus/platform/devices/sound/driver /sys/bus/aprbus/devices/*/driver',
            'grep -H . /sys/class/remoteproc/remoteproc*/name /sys/class/remoteproc/remoteproc*/state',
            "cat /sys/kernel/debug/devices_deferred | grep -Ei 'sound|apr|q6|cirrus|cs35|cs40|adsp|audio'",
            "dmesg | grep -Ei 'ASoC|sndcard|sm8250.*snd|sm8150.*snd|sound:|sound .*probe|cs35l36|q6asm|q6adm|q6afe|q6core|apr_audio_svc|adsp.*(fail|crash|boot|running)|avc: denied.*(snd|asound|audio_device)' | tail -n 80",
            'ls -ld /sys/class/leds/vibrator /sys/class/timed_output/vibrator',
            "dmesg | grep -Ei 'cs40l2x|cs40l25a|DSP init:|DSP diag:' | tail -n 20",
            "dmesg | grep -Ei 'Flame Media R11|Flame AVCS|Flame ASM opcode|ADM DSP error|ADM packet not transmitted|ADM close not confirmed|AFE.*(failed|error|timed out)|q6core.*(topolog|timeout)|cs35l36.*(fail|error|fault)' | tail -n 26"
        )) {
            try {
                $s = Read-Phone $q 12 -Optional
                if ($s) { Write-Report ($q + [Environment]::NewLine + $s) }
            } catch { Write-Report '补充日志不可读。' }
        }
    }
    if ($script:restore) {
        try {
            [void](Invoke-Bridge "-s $script:serial unroot" 15)
            Start-Sleep -Seconds 3
            [void](Invoke-Bridge "-s $script:serial wait-for-device" 25)
            if ((Read-Phone 'id -u') -ne '2000') { throw 'UID' }
            Write-Report 'ADB restored uid=2000'
        } catch {
            $script:exitCode = 1
            Write-Report '未确认 ADB 权限恢复，请在可信电脑上重新连接执行 adb unroot，再用 adb shell id -u 确认返回 2000。'
        }
    }
    Write-Host ("请返回本文件 " + $report)
}
exit $script:exitCode
