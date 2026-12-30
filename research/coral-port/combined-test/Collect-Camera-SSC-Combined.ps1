# Collect camera + SSC status after manual tests. No camera/sensor/DSP start.
[CmdletBinding()]
param([switch]$Root)
$ErrorActionPreference = 'Stop'
$serial = 'FLAME618'
$adb = Join-Path (Get-Location).Path 'adb.exe'
if (-not (Test-Path -LiteralPath $adb -PathType Leaf)) { throw 'Run from platform-tools containing .\adb.exe.' }
$path = Join-Path (Get-Location).Path ('Flame-Camera-SSC-{0}-{1}.txt' -f (Get-Date -Format 'yyyyMMdd-HHmmss-fff'),$PID)
$encoding = New-Object System.Text.UTF8Encoding($false)
[System.IO.File]::WriteAllText($path, '', $encoding)
function Add-Log([string]$Text) { [System.IO.File]::AppendAllText($path, $Text + [Environment]::NewLine, $encoding) }
# Windows CreateProcess quoting (CommandLineToArgvW). Single remote shell argument
# preserves POSIX quoting; no PowerShell pipeline with native stderr conversion.
function Quote-Arg([string]$Value) {
    if ($Value.Length -gt 0 -and $Value -notmatch '[\s"]') { return $Value }
    $b = New-Object System.Text.StringBuilder
    [void]$b.Append('"'); $slashes = 0
    foreach ($ch in $Value.ToCharArray()) {
        if ($ch -eq '\') { $slashes++; continue }
        if ($ch -eq '"') { [void]$b.Append(('\' * (2*$slashes+1))); [void]$b.Append('"') }
        else { if ($slashes) { [void]$b.Append(('\' * $slashes)) }; [void]$b.Append($ch) }
        $slashes = 0
    }
    if ($slashes) { [void]$b.Append(('\' * (2*$slashes))) }
    [void]$b.Append('"'); return $b.ToString()
}
function Invoke-ADB([string[]]$Arguments,[int]$Seconds=10) {
    $all=@('-s',$serial)+$Arguments
    $p = New-Object System.Diagnostics.Process
    $p.StartInfo.FileName=$adb
    $p.StartInfo.Arguments=($all | ForEach-Object { Quote-Arg $_ }) -join ' '
    $p.StartInfo.UseShellExecute=$false
    $p.StartInfo.CreateNoWindow=$true
    $p.StartInfo.RedirectStandardOutput=$true
    $p.StartInfo.RedirectStandardError=$true
    $out=''; $err=''; $code=-1; $timed=$false; $pipeIncomplete=$false
    $started=$false
    try {
        if (-not $p.Start()) { throw 'Process.Start returned false' }
        $started=$true
        $o=$p.StandardOutput.ReadToEndAsync(); $e=$p.StandardError.ReadToEndAsync()
        if (-not $p.WaitForExit($Seconds*1000)) {
            $timed=$true
            try { $p.Kill() } catch { }
            [void]$p.WaitForExit(1500)
        }
        if ($p.HasExited) { $code=$p.ExitCode }
        if ($o.Wait(1200)) { $out=$o.Result } else { $pipeIncomplete=$true }
        if ($e.Wait(1200)) { $err=$e.Result } else { $pipeIncomplete=$true }
    } catch { $err += ('collector exception: '+ $_.Exception.Message) }
    finally {
        if ($started) { try { if (-not $p.HasExited) { $p.Kill() } } catch { } }
        $p.Dispose()
    }
    return [pscustomobject]@{Stdout=$out; Stderr=$err; ExitCode=$code; TimedOut=$timed; PipeIncomplete=$pipeIncomplete; Command=('.\adb.exe '+(($all | ForEach-Object { Quote-Arg $_ }) -join ' '))}
}
function Write-Result([object]$Result,[string]$Filter='') {
    Add-Log ("COMMAND: " + $Result.Command)
    Add-Log ("EXIT={0} TIMEOUT={1} PIPE_INCOMPLETE={2}" -f $Result.ExitCode,$Result.TimedOut,$Result.PipeIncomplete)
    $output=$Result.Stdout
    if ($Filter -and $output) {
        $kept=@($output -split '\r?\n' | Where-Object { $_ -match $Filter })
        $output=$kept -join [Environment]::NewLine
        Add-Log ("FILTERED OUTPUT: {0} matched lines" -f $kept.Count)
    }
    if ($output.Length -gt 2000000) { $output=$output.Substring(0,2000000)+"`r`n[collector output truncated]" }
    if ($output) { Add-Log $output.TrimEnd() } else { Add-Log '[no stdout / no matches]' }
    if ($Result.Stderr) { Add-Log ('STDERR: '+$Result.Stderr.TrimEnd()) }
}
function Gather([string]$Label,[string[]]$Arguments,[int]$Seconds=10,[string]$Filter='') {
    Write-Host ("Collecting {0}..." -f $Label)
    Add-Log ("`r`n===== {0} =====" -f $Label)
    $r=Invoke-ADB $Arguments $Seconds
    Write-Result $r $Filter
}
Add-Log 'Flame Camera + SSC read-only diagnostic; no image capture, no sensor registration/subscription, no service/DSP restart.'
Add-Log ('Started: '+ (Get-Date -Format o)); Add-Log ('ADB target: '+$serial); Add-Log ('Root requested: '+$Root.IsPresent)
$restoreNonRoot=$false
try {
    $identity=Invoke-ADB @('shell','id -u') 6
    Add-Log '===== ORIGINAL ADB UID ====='; Write-Result $identity
    if ($identity.TimedOut -or $identity.ExitCode -ne 0 -or $identity.Stdout.Trim() -notin @('0','2000')) { throw 'Cannot verify FLAME618 ADB identity. Check connection; see TXT.' }
    if ($Root -and $identity.Stdout.Trim() -eq '2000') {
        # Record intent before attempting adbd restart, even if root call times out.
        $restoreNonRoot=$true
        Gather 'Optional adb root' @('root') 12
        Gather 'Wait after adb root' @('wait-for-device') 18
        Gather 'Actual ADB UID after root request' @('shell','id -u') 6
    } elseif ($Root -and $identity.Stdout.Trim() -eq '0') { Add-Log 'ADB already root; preserve original root state.' }
    Gather 'Kernel / boot identity / SELinux' @('shell','uname -r; cat /proc/sys/kernel/random/boot_id; cat /proc/uptime; getenforce; id -u') 8
    $props=@('ro.product.vendor.device','ro.build.version.release','sys.boot_completed','ro.boot.flame_sensor_registry','vendor.flame.sensor.registry_ready','vendor.flame.sensor.slpi_attempted','vendor.flame.sensor.slpi_boot_ok','vendor.flame.sensor.slpi_safe_skip','vendor.flame.sensor.ssc_ready','vendor.flame.sensor.listener_registered','vendor.flame.sensor.first_hal_released','vendor.flame.sensor.finish_stop_service','vendor.flame.sensor.ramdir','vendor.flame.sensor.mountdir')
    $services=@('vendor.flame-sensor-guard','vendor.flame-sensor-seed','vendor.flame-slpi-start','vendor.flame-slpi-late-baseline','vendor.flame-ssc-gate','vendor.flame-ssc-wait','vendor.sensors','vendor.sensors.qti','vendor.sensors-hal-2-0-multihal','vendor.camera-provider-2-4','vendor.contexthub-default','vendor.chre','init-sensors-sh','sensorservice','cameraserver')
    $props+=@($services | ForEach-Object { 'init.svc.'+$_ })
    # Exact names only, labels distinguish empty/missing from a verified value.
    $propertyCommand=($props | ForEach-Object { "echo [$_]; getprop $_" }) -join '; '
    Gather 'Boot gate properties / real service states' @('shell',$propertyCommand) 12
    Gather 'Flame SLPI manual marker' @('shell','cat /sys/devices/platform/soc@0/5c00000.remoteproc/flame_slpi_manual_boot') 5
    Gather 'Four remoteproc names / states' @('shell','for i in 0 1 2 3; do echo remoteproc$i; cat /sys/class/remoteproc/remoteproc$i/name /sys/class/remoteproc/remoteproc$i/state; done') 8
    Gather 'SDSP and camera buffer device labels / modes' @('shell','ls -ldZ /dev/fastrpc-sdsp /dev/fastrpc-sdsp-secure /dev/sdsprpc-smd /dev/dma_heap/system') 5
    Gather 'Registry metadata ONLY (no file contents)' @('shell','ls -ldZ /mnt/vendor/flame-persist-ro /mnt/vendor/persist/sensors /mnt/vendor/persist/sensors/registry /mnt/vendor/persist/sensors/registry/registry /mnt/vendor/persist/sensors/registry/sns_reg_version') 5
    Gather 'Relevant mount identity' @('shell','cat /proc/self/mountinfo') 5 ' /mnt( |/vendor/(flame-persist-ro|persist/sensors)( |/))'
    Gather 'Camera media devices, no capture' @('shell','ls -ldZ /dev/media* /dev/video* /dev/v4l-subdev*; ls -l /sys/bus/i2c/drivers/imx363') 8
    Gather 'SensorService actual list / active connections / recent events' @('shell','dumpsys -t 10 sensorservice') 14
    Gather 'CameraService actual provider/device status' @('shell','dumpsys -t 10 media.camera') 14
    Gather 'ContextHub service status' @('shell','dumpsys -t 6 contexthub') 9
    Gather 'HIDL service list (relevant rows)' @('shell','lshal') 12 '(?i)sensors?|camera|context.?hub|chre|permission|denied|error|failed'
    Gather 'Binder service list (relevant rows)' @('shell','service list') 8 '(?i)sensors?|camera|context.?hub|chre|permission|denied|error|failed'
    Gather 'Exact boot gate / real listener tags' @('logcat','-b','main','-b','system','-d','-v','threadtime','-s','FlameSlpiStart:V','FlameSscReady:V','FlameSensors:V','FlameSensorListener:V','*:S') 10
    $relevant='(?i)flame[-_ ]?sensor|FlameSlpiStart|FlameSscReady|FlameSensorListener|sensor_factory|sensors.*(?:ssc|registry|hal|factory|qmi)|ssc_connection|sns_registry|(?:SensorService|SensorDevice|CameraService|CameraProvider|libcamera|IMX363|camss|CHRE|ContextHub)|avc:.*(?:sensor|camera|fastrpc|qrtr|flame|chre|video_device|dmabuf)|(?:vendor\.sensors|vendor\.flame-ssc|vendor\.flame-slpi|vendor\.flame-sensor)|Permission denied'
    Gather 'Relevant recent Android logs / AVC' @('logcat','-b','all','-d','-t','4000','-v','threadtime') 12 $relevant
    $kernelRe='(?i)remoteproc|\bslpi\b|fastrpc|\bsdsp\b|\bqrtr\b|sensor|flame.sensor|camss|imx363|v4l2|camera|iommu.*fault|smmu.*fault|avc:.*(?:sensor|camera|fastrpc|qrtr|flame|chre|video_device|dmabuf)|panic|watchdog|permission denied'
    Gather 'Kernel ring log (relevant lines, permissions reported)' @('shell','dmesg') 10 $kernelRe
    Gather 'Kernel logcat buffer (if available)' @('logcat','-b','kernel','-d','-t','2200','-v','threadtime') 10 $kernelRe
    Gather 'Pstore directory / relevant bounded tail (if accessible)' @('shell','ls -lZ /sys/fs/pstore; for f in /sys/fs/pstore/dmesg-ramoops* /sys/fs/pstore/console-ramoops*; do if [ -f "$f" ]; then echo "PSTORE $f"; tail -n 240 "$f"; fi; done') 10 ('(?i)PSTORE|ramoops|denied|no such|cannot|'+$kernelRe.Substring(4))
} catch {
    Add-Log ('COLLECTOR ERROR: '+ $_.Exception.Message)
    Write-Warning $_.Exception.Message
} finally {
    if ($restoreNonRoot) {
        Gather 'Restore original non-root ADB state' @('unroot') 12
        Gather 'Wait after restoring ADB' @('wait-for-device') 18
        $endUid=Invoke-ADB @('shell','id -u') 6
        Add-Log '===== FINAL ADB UID (must be 2000) ====='; Write-Result $endUid
        if ($endUid.ExitCode -ne 0 -or $endUid.Stdout.Trim() -ne '2000') { Add-Log 'WARNING: restore NOT verified. Check .\adb.exe -s FLAME618 shell id -u; run .\adb.exe -s FLAME618 unroot if appropriate.'; Write-Warning 'Original non-root state could not be verified; see TXT.' }
    }
    Add-Log ('Finished: '+(Get-Date -Format o))
    Write-Host ('Return this one TXT: '+$path)
}
