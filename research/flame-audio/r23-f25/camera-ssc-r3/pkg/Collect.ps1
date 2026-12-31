# Collect camera + SSC status after manual tests. No camera/sensor/DSP start.
[CmdletBinding()]
param([switch]$Root)
$ErrorActionPreference = 'Stop'
$serial = 'FLAME618'
$adb = Join-Path (Get-Location).Path 'adb.exe'
if (-not (Test-Path -LiteralPath $adb -PathType Leaf)) { throw 'Run from platform-tools containing .\adb.exe.' }
$path = Join-Path (Get-Location).Path ('Flame-Camera-SSC-R3-{0}-{1}.txt' -f (Get-Date -Format 'yyyyMMdd-HHmmss-fff'),$PID)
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
Add-Log 'Flame Camera + SSC read-only diagnostic R3; no image capture, no sensor registration/subscription, no service/DSP restart.'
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
    Gather 'Preview and sensor events' @('logcat','-d','-t','80','-s','FlameR3:I') 5
    Gather 'Seed identity and storage metadata' @('shell','sha256sum /vendor/bin/flame_sensor_seed; ls -ldZ /mnt/vendor/flame-sensor-stage/registry-candidate /mnt/vendor/flame-sensor-stage/registry-candidate/registry /mnt/vendor/flame-persist-ro/sensors/registry/sns_reg_version') 6
    $props=@('ro.product.vendor.device','ro.build.version.release','ro.boot.slot_suffix','ro.boot.slot','sys.boot_completed','ro.boot.flame_sensor_registry','vendor.flame.sensor.registry_ready','vendor.flame.sensor.slpi_attempted','vendor.flame.sensor.slpi_boot_ok','vendor.flame.sensor.slpi_safe_skip','vendor.flame.sensor.ssc_ready','vendor.flame.sensor.listener_registered','vendor.flame.sensor.first_hal_released','vendor.flame.sensor.finish_stop_service','vendor.flame.sensor.ramdir','vendor.flame.sensor.mountdir')
    $services=@('vendor.flame-sensor-guard','vendor.flame-sensor-seed','vendor.flame-slpi-start','vendor.flame-slpi-late-baseline','vendor.flame-ssc-gate','vendor.flame-ssc-wait','vendor.flame-ssc-deadline','vendor.sensors','vendor.lowi','vendor.sensors.qti','vendor.sensors-hal-2-0-multihal','vendor.camera-provider-2-4','vendor.contexthub-default','vendor.chre','init-sensors-sh','sensorservice','cameraserver')
    $props+=@($services | ForEach-Object { 'init.svc.'+$_ })
    # Exact names only, labels distinguish empty/missing from a verified value.
    # Literal printf arguments avoid the Android shell expanding [property] as a glob.
    $propertyCommand=($props | ForEach-Object { "printf '%s=' '$_'; getprop '$_'" }) -join '; '
    Add-Log 'Property key= with an empty value means absent/unreadable from this shell, not readiness or zero.'
    Gather 'Boot gate properties / real service states' @('shell',$propertyCommand) 12
    # Follow the public platform-bus symlink, not a guessed /soc or /soc@0 path.
    Gather 'Flame SLPI canonical platform path / marker / labels' @('shell','d=/sys/bus/platform/devices/5c00000.remoteproc; printf "%s\n" "PLATFORM LINK"; ls -ldZ "$d"; readlink -f "$d"; printf "%s\n" "REMOTE PROC 0 LINK"; readlink -f /sys/class/remoteproc/remoteproc0; printf "%s\n" "MANUAL MARKER"; ls -lZ "$d/flame_slpi_manual_boot"; cat "$d/flame_slpi_manual_boot"; printf "%s\n" "SLPI NAME AND STATE LABELS"; ls -lZ "$d/remoteproc/remoteproc0/name" "$d/remoteproc/remoteproc0/state"') 7
    Gather 'Four remoteproc names / states' @('shell','for i in 0 1 2 3; do echo remoteproc$i; cat /sys/class/remoteproc/remoteproc$i/name /sys/class/remoteproc/remoteproc$i/state; done') 8
    Gather 'SDSP and camera buffer device labels / modes' @('shell','ls -ldZ /dev/fastrpc-sdsp /dev/fastrpc-sdsp-secure /dev/sdsprpc-smd /dev/dma_heap/system') 5
    Gather 'Registry metadata ONLY (no file contents)' @('shell','ls -ldZ /mnt/vendor/flame-persist-ro /mnt/vendor/persist/sensors /mnt/vendor/persist/sensors/registry /mnt/vendor/persist/sensors/registry/registry /mnt/vendor/persist/sensors/registry/sns_reg_version') 5
    $mountRe=' (?:/vendor(?: |/)|/mnt(?: |/vendor/(?:flame-persist-ro|persist/(?:sensors|audio))(?: |/)))'
    Gather 'Shell vendor and relevant registry mount identity' @('shell','cat /proc/self/mountinfo') 5 $mountRe
    Gather 'PID 1 vendor and registry mount identity (permissions reported)' @('shell','cat /proc/1/mountinfo') 5 $mountRe
    Gather 'Actual sensor / camera process argv and domain (matching rows only)' @('shell','ps -A -o LABEL,USER,PID,PPID,ARGS') 8 '(?i)flame_(?:sensor_seed|slpi_start|ssc_gate|sscrpcd)|(?:^|[ /])(?:sscrpcd|sensors[.]qti|chre_daemon_msm)(?=$|[ ])|(?:^|[ /])android[.]hardware[.](?:sensors|camera|contexthub)|cameraserver|system_server|permission denied|bad -o|unknown option|invalid option' 
    # Identity only: no contents of calibration, registry, proprietary libraries or camera images.
    # A new kernel plus an old vendor is not a paired boot. Check unique payload files
    # as well as exact modified policy/init files in the consumed live /vendor mount.
    $vendorFiles=@('/vendor/bin/flame_sensor_seed','/vendor/bin/flame_ssc_gate','/vendor/bin/flame_sscrpcd','/vendor/lib64/libflame_chre_sdsp.so','/vendor/etc/init/flame-sensor-seed.rc','/vendor/etc/init/vendor.sensors.sscrpcd.rc','/vendor/etc/init/init.flame618.rc','/vendor/etc/init/android.hardware.sensors@2.0-service-multihal.rc','/vendor/etc/ueventd.rc','/vendor/etc/selinux/vendor_file_contexts','/vendor/etc/selinux/vendor_property_contexts','/vendor/etc/selinux/vendor_sepolicy.cil','/vendor/bin/hw/android.hardware.camera.provider@2.4-service_64','/vendor/lib64/hw/camera.msmnile.so','/vendor/etc/init/android.hardware.camera.provider@2.7-service-google.rc','/vendor/etc/vintf/manifest/android.hardware.camera.provider@2.7-service-google.xml','/vendor/lib64/libflame_mapper5.so','/vendor/lib64/libcamera.so','/vendor/lib64/libcamera/ipa/ipa_soft_simple.so','/vendor/lib64/libcamera/ipa/ipa_soft_simple.so.sign')
    # Per-file result with explicit path, inode metadata and SHA; missing/denied stdout/stderr remain visible.
    $vendorCommand=('for f in '+($vendorFiles -join ' ')+'; do printf "%s\n" "$f"; ls -ldZ "$f"; ls_rc=$?; sha256sum "$f"; sha_rc=$?; printf "LS_RC=%s SHA_RC=%s\n" "$ls_rc" "$sha_rc"; done')
    Gather 'Current vendor unique camera / SSC files - identity and SHA256' @('shell',$vendorCommand) 22
    Gather 'Current vendor policy - only SLPI genfs label rows' @('shell',"grep -E 'genfscon.*(5c00000[.]remoteproc|flame_slpi_manual_boot)' /vendor/etc/selinux/vendor_sepolicy.cil") 5
    Gather 'Camera media devices, no capture' @('shell','ls -ldZ /dev/media* /dev/video* /dev/v4l-subdev*; ls -l /sys/bus/i2c/drivers/imx363') 8
    Gather 'SensorService actual list / active connections / recent events' @('shell','dumpsys -t 10 sensorservice') 14
    Gather 'CameraService actual provider/device status' @('shell','dumpsys -t 10 media.camera') 14
    Gather 'F25 audio calibration and runtime status (metadata only)' @('shell','getprop vendor.flame.audio.persist_stage; ls -ldZ /dev/snd/controlC0 /dev/snd/pcmC0D42c /dev/msm_audio_cal /mnt/vendor/persist/audio/audio.cal; sha256sum /vendor/bin/flame_audio_persist_check /vendor/etc/init/flame_memfd.rc; getprop sys.use_memfd') 10
    Gather 'F25 machine probe stage / owner / deferred devices' @('shell','cat /sys/module/snd_soc_sm8250/parameters/flame_r9_stage /sys/module/snd_soc_sm8250/parameters/flame_r9_errno /sys/module/flame_audio_owner/parameters/normal_init; cat /sys/kernel/debug/devices_deferred; cat /proc/asound/cards /proc/asound/pcm') 10
    Gather 'F25 audio HAL and policy state' @('shell','dumpsys -t 8 media.audio_flinger') 12 '(?i)output thread|active tracks|standby|device|error|permission denied|flame|speaker'
    Gather 'F25 audio log' @('logcat','-d','-b','main','-b','system','-s','FlameAudioVerify:V','audio_hw_primary:V','ACDB-LOADER:V','*:S') 10
    Gather 'ContextHub service status' @('shell','dumpsys -t 6 contexthub') 9
    Gather 'HIDL service list (relevant rows)' @('shell','lshal') 12 '(?i)sensors?|camera|context.?hub|chre|permission|denied|error|failed'
    Gather 'Binder service list (relevant rows)' @('shell','service list') 8 '(?i)sensors?|camera|context.?hub|chre|permission|denied|error|failed'
    Gather 'Exact boot gate / real listener tags' @('logcat','-b','main','-b','system','-d','-v','threadtime','-s','FlameSlpiStart:V','FlameSscReady:V','FlameSensors:V','FlameSensorListener:V','*:S') 10
    Gather 'Init parser / service startup evidence (only camera/SSC relevant lines)' @('logcat','-b','main','-b','system','-d','-v','threadtime','-s','init:V','*:S') 10 '(?i)flame[_-](?:sensor|slpi|ssc)|vendor[.]sensors|camera-provider|flame618[.]rc|vendor[.]sensors[.]sscrpcd[.]rc|vendor_flame_(?:sensor|slpi|ssc)'
    $relevant='(?i)FlameR3|flame[-_ ]?sensor|FlameSlpiStart|FlameSscReady|FlameSensorListener|sensor_factory|sensors.*(?:ssc|registry|hal|factory|qmi)|ssc_connection|sns_registry|(?:SensorService|SensorDevice|CameraService|CameraProvider|libcamera|IMX363|camss|CHRE|ContextHub)|avc:.*(?:sensor|camera|fastrpc|qrtr|flame|chre|video_device|dmabuf)|(?:vendor\.sensors|vendor\.flame-ssc|vendor\.flame-slpi|vendor\.flame-sensor)|Permission denied'
    Gather 'Relevant recent Android logs / AVC' @('logcat','-b','all','-d','-t','4000','-v','threadtime') 12 $relevant
    $kernelRe='(?i)cs35l36|snd-sm8250|q6afe|q6core|Flame native|msm_audio_cal|sound.*(?:probe|defer|error)|remoteproc|\bslpi\b|fastrpc|\bsdsp\b|\bqrtr\b|sensor|flame.sensor|camss|imx363|v4l2|camera|iommu.*fault|smmu.*fault|avc:.*(?:sensor|camera|fastrpc|qrtr|flame|chre|video_device|dmabuf)|panic|watchdog|permission denied'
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
