$ErrorActionPreference='Stop'
Set-Location -LiteralPath $PSScriptRoot
$log=Join-Path $PSScriptRoot ("R21-Check-"+(Get-Date -Format yyyyMMdd-HHmmss)+".txt")
function Record([string]$message) { Write-Host $message; Add-Content -LiteralPath $log -Value $message -Encoding ASCII }
$target=@('-s','FLAME618')
function Read-One([string]$command) {
    $result=& adb.exe @target shell $command
    if($LASTEXITCODE -ne 0 -or @($result).Count -ne 1){throw 'ADB_READ_FAILED'}
    return "$result".Trim()
}
function Wait-Uid([string]$expected) {
    for($i=0;$i -lt 25;$i++) {
        Start-Sleep -Milliseconds 800
        try { $u=& adb.exe @target shell id -u 2>$null } catch {continue}
        if($LASTEXITCODE -eq 0 -and "$u" -eq $expected){return}
    }
    throw 'ADB_RECONNECT_FAILED'
}
$probe=@'
set -eu
test "$(cat /proc/sys/kernel/random/boot_id)" = BOOT_TOKEN || exit 6
test "$(getenforce)" = Enforcing || exit 7
logcat -b main -d -v threadtime -s audio_hw_cirrus_playback:E audio_hw_primary:E 2>/dev/null |
awk -v p=PID_TOKEN '$3==p && /Cirrus SP calibration IOCTL failure/{a++}
$3==p && /original Cirrus native prefix rejected/{b++}
$3==p && /real playback write refused ret=-129/{c++}
END{print "IOCTL222_FAILURE_SEEN=" (a>0);print "PREFIX_FAILURE_SEEN=" (b>0);print "WRITE129_SEEN=" (c>0)}'
f=/mnt/vendor/persist/audio/audio.cal
g=/mnt/vendor/flame-persist-ro/audio/audio.cal
for x in "$f" "$g"; do
  test -f "$x" && test ! -L "$x" && test "$(readlink -f "$x")" = "$x" || exit 8
done
awk '$5=="/mnt/vendor/flame-persist-ro" && $4=="/" && $6~/^ro(,|$)/ && $0~/ - ext4 / && $NF~/^ro(,|$)/ {a++}
$5=="/mnt/vendor/persist/audio" && $4=="/audio" && $6~/^ro(,|$)/ {b++}
END {exit !(a==1 && b==1)}' /proc/self/mountinfo || exit 9
test "$(stat -c %d:%i "$f")" = "$(stat -c %d:%i "$g")" || exit 10
case "$(stat -c %s "$f")" in 24|32) ;; *) exit 11;; esac
test "$(stat -c %h "$f")" = 1 || exit 12
dd if="$f" bs=24 count=1 2>/dev/null | od -An -tu4 -v | awk '
{for(i=1;i<=NF;i++){if($i !~ /^[0-9]+$/)exit 13;v[++n]=$i}}
END{if(n!=6)exit 14
print "L_STATUS_OK=" (v[1]==1)
print "R_STATUS_OK=" (v[4]==1)
print "L_RANGE_OK=" (v[3]>=7804 && v[3]<=9538)
print "R_RANGE_OK=" (v[6]>=7804 && v[6]<=9538)}'
'@
$restore=$false
$rc=1
try {
    if((Read-One 'getprop ro.product.device') -ne 'flame' -or (Read-One 'uname -r') -ne '6.18.39-4k-g3dd93d5f1d92-dirty' -or (Read-One 'id -u') -ne '2000'){throw 'DEVICE_OR_UID_MISMATCH'}
    $boot=Read-One 'cat /proc/sys/kernel/random/boot_id'
    if($boot -notmatch '^[a-f0-9-]{36}$' -or !(Test-Path -LiteralPath "./Flame-R21-HAL-init-$boot.attempt")){throw 'NO_MATCHING_BOOT_MARKER'}
    $native=Get-ChildItem -Filter 'Flame-R21-NormalAudio-*-native-live.log' | Sort-Object LastWriteTime -Descending | Select-Object -First 1
    if(!$native -or !(Select-String -LiteralPath ($native.FullName -replace '-native-live.log$','.txt') -SimpleMatch $boot -Quiet)){throw 'LOG_BOOT_MISMATCH'}
    $match=Select-String -LiteralPath $native.FullName -Pattern 'pid=([0-9]+) Flame Native real playback write refused ret=-129$' | Select-Object -First 1
    if(!$match){throw 'NO_WRITE129'}
    $probe=$probe.Replace('BOOT_TOKEN',$boot).Replace('PID_TOKEN',$match.Matches[0].Groups[1].Value).Replace("`r",'')
    if((Read-Host 'Trusted USB only. Temporary adb root, local 24-byte calibration check, flags only. Type YES') -cne 'YES'){throw 'CANCELLED'}
    $restore=$true
    & adb.exe @target root
    Wait-Uid '0'
    $flags=($probe+"`nexit 0 #`n") | & adb.exe @target shell -T sh
    $status=$LASTEXITCODE
    foreach($line in $flags){if($line -cmatch '^(IOCTL222_FAILURE_SEEN|PREFIX_FAILURE_SEEN|WRITE129_SEEN|[LR]_(STATUS|RANGE)_OK)=[01]$'){Record $line}else{throw 'OUTPUT_REJECTED'}}
    if($status -ne 0 -or @($flags).Count -ne 7){throw "PROBE_INCOMPLETE_$status"}
    $rc=0
} catch {
    if($_.Exception.Message -cmatch '^[A-Z_0-9-]+$'){Record $_.Exception.Message}else{Record 'CHECK_FAILED'}
} finally {
    if($restore){
        try { & adb.exe @target unroot; Wait-Uid '2000'; Record 'RESTORED_UID=2000' }
        catch {Record 'WARNING: CHECK adb -s FLAME618 unroot'; $rc=1}
    }
    Write-Host $log
}
exit $rc
