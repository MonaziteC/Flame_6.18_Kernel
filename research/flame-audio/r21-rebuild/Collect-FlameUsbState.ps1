param([string]$Serial = 'FLAME618', [string]$Adb)
$ErrorActionPreference = 'Stop'
if ([string]::IsNullOrWhiteSpace($Adb)) {
  $scriptDir = Split-Path -LiteralPath $MyInvocation.MyCommand.Path
  if ([string]::IsNullOrWhiteSpace($scriptDir)) { throw 'Run this script using powershell.exe -File.' }
  $Adb = Join-Path $scriptDir 'adb.exe'
}
if (-not (Test-Path -LiteralPath $Adb -PathType Leaf)) { throw 'Place this script beside adb.exe or pass -Adb.' }
$state = (& $Adb -s $Serial get-state 2>$null | Out-String).Trim()
if ($LASTEXITCODE -ne 0 -or $state -ne 'device') { throw 'Connect the already authorized Pixel 4. Use -Serial if its serial differs.' }
$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
$remote = "/data/local/tmp/flame-usb-state-$stamp"
$local = Join-Path ([System.IO.Path]::GetTempPath()) "flame-usb-state-$stamp.sh"
$out = Join-Path (Get-Location) "Flame-USB-State-$stamp.txt"
$body = @'
#!/system/bin/sh
trap '' HUP
sample() {
  printf '\n=== sample %s ===\n' "$1"
  printf 'uptime='; cat /proc/uptime
  for p in /sys/class/power_supply/usb/present /sys/class/power_supply/usb/online /sys/class/udc/*/state /sys/class/android_usb/android*/state /sys/class/typec/port*/data_role /sys/class/typec/port*/power_role; do
    case "$p" in *'*'*) printf '%s=ABSENT_OR_INACCESSIBLE\n' "$p"; continue;; esac
    printf '%s=' "$p"; cat "$p" 2>&1
  done
  for p in /sys/class/typec/port*-partner; do
    [ -e "$p" ] && printf 'partner=%s PRESENT\n' "$p"
  done
}
framework() {
  printf '\n=== UsbDeviceManager state ===\n'
  usb_dump=$(timeout 3 dumpsys usb 2>&1); ds=$?
  printf 'dumpsys_status=%s\n' "$ds"
  printf '%s\n' "$usb_dump" | grep -E '^[[:space:]]*(connected|configured|host_connected|source_power|sink_power|usb_charging|current_mode|current_power_role|current_data_role|current_functions|current_gadget_hal_version)[[:space:]]*[:=]|USB_STATE=|SUBSYSTEM=udc|Usb state update|Start monitoring|Cannot open|Permission Denial' | tail -60
  [ -n "$usb_dump" ] || printf 'DUMPSYS_EMPTY\n'
}
printf 'sys.usb.controller='; getprop sys.usb.controller
printf 'SELinux='; getenforce
printf '\n=== existing USB/Type-C classes and drivers ===\n'
ls -ld /sys/class/udc /sys/class/udc/* /sys/class/android_usb /sys/class/android_usb/* /sys/class/typec /sys/class/typec/* /sys/class/usb_role /sys/class/usb_role/* /sys/class/power_supply/tcpm* /sys/bus/platform/drivers/qcom,pmic-typec/* 2>&1
for p in /sys/class/udc/*/state /sys/class/android_usb/android*/state; do
  case "$p" in *'*'*) continue;; esac
  readlink -f "$p" 2>&1; ls -lZ "$p" 2>&1
done
printf '\n=== prior gadget monitor state logs ===\n'
timeout 3 logcat -d -s UsbDeviceManager UsbDeviceManagerJNI 2>&1 | grep -E 'Start monitoring|Cannot open|Usb state update|USB controller name|Permission denied' | tail -20
printf '\n=== READY: hold cable 4 sec, unplug 12 sec, replug and wait ===\n'
i=0
while [ "$i" -lt 30 ]; do
  sample "$i"
  if [ $((i % 10)) -eq 0 ]; then framework; fi
  i=$((i + 1))
  sleep 1
done
framework
printf '\n=== DONE ===\n'
'@
try {
    [IO.File]::WriteAllText($local, ($body -replace "`r`n", "`n"), [Text.Encoding]::ASCII)
    & $Adb -s $Serial push $local "$remote.sh"
    if ($LASTEXITCODE -ne 0) { throw 'Could not send the collector.' }
    & $Adb -s $Serial shell "nohup sh $remote.sh >$remote.txt 2>&1 </dev/null &"
    if ($LASTEXITCODE -ne 0) { throw 'Could not start the collector.' }
    Write-Host 'Keep the cable connected for 4 seconds.'
    Start-Sleep -Seconds 4
    Write-Host 'UNPLUG the USB cable now; leave disconnected for 12 seconds.'
    Start-Sleep -Seconds 12
    Write-Host 'REPLUG the USB cable now; wait for collection to finish.'
    Start-Sleep -Seconds 35
    $ready = $false
    for ($i=0; $i -lt 10; $i++) {
        $state = (& $Adb -s $Serial get-state 2>$null | Out-String).Trim()
        if ($LASTEXITCODE -eq 0 -and $state -eq 'device') { $ready = $true; break }
        Start-Sleep -Seconds 1
    }
    if (-not $ready) { throw "ADB has not returned. Reconnect as usual then run: .\adb.exe -s $Serial pull $remote.txt" }
    & $Adb -s $Serial pull "$remote.txt" $out
    if ($LASTEXITCODE -ne 0) { throw 'Could not retrieve the report.' }
    if (-not (Select-String -LiteralPath $out -SimpleMatch '=== DONE ===' -Quiet)) {
        Write-Warning 'Collection was interrupted or the shell command was unavailable. Keep this partial report; no retry is needed yet.'
    }
    & $Adb -s $Serial shell "rm -f $remote.sh $remote.txt"
    Write-Host "Report: $out"
} finally {
    Remove-Item -LiteralPath $local -ErrorAction SilentlyContinue
}
