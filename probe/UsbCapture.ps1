# Imported by both Windows helpers. No installation, push, policy change or adb root.
function Get-FlameAdb {
    $candidate = Join-Path $PSScriptRoot 'adb.exe'
    if (Test-Path -LiteralPath $candidate) { return $candidate }
    $app = Get-Command adb.exe -CommandType Application -ErrorAction SilentlyContinue
    if ($app) { return $app.Source }
}
function Invoke-FlameShell([string]$AdbPath,[string]$Script,[int]$TimeoutMs=4500) {
    if (!$AdbPath) { return }
    $p = New-Object Diagnostics.Process
    try {
        $i = New-Object Diagnostics.ProcessStartInfo
        $i.FileName=$AdbPath
        # -d selects one USB transport, never emulators or network devices.
        $i.Arguments='-d shell -T sh'
        $i.UseShellExecute=$false; $i.CreateNoWindow=$true
        $i.RedirectStandardInput=$true; $i.RedirectStandardOutput=$true; $i.RedirectStandardError=$true
        $p.StartInfo=$i
        if (!$p.Start()) { return }
        $out=$p.StandardOutput.ReadToEndAsync(); $err=$p.StandardError.ReadToEndAsync()
        $p.StandardInput.Write(($Script.Replace("`r","") + "`n"))
        $p.StandardInput.Close()
        if (!$p.WaitForExit($TimeoutMs)) { $p.Kill(); return }
        if ($p.ExitCode -eq 0 -and $out.Wait(500)) { return $out.Result }
    } catch { return } finally { $p.Dispose() }
}
function Get-FlameLive([string]$AdbPath,[string]$RunId) {
    if ($RunId -cnotmatch '^[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}$') { return }
    $body=@'
[ "$(cat /proc/sys/kernel/random/boot_id 2>/dev/null)" = '@RUN@' ] || exit 1
[ "$(getprop ro.product.device)" = flame ] || exit 1
[ "$(getenforce)" = Enforcing ] || exit 1
state() {
    v=$(getprop "$1" 2>/dev/null) || { printf unknown; return; }
    case "$v" in running|stopped|restarting|stopping) printf %s "$v";; *) printf unknown;; esac
}
bc=$(getprop sys.boot_completed)
case "$bc" in 0|1) ;; *) bc=unknown;; esac
sf=$(state init.svc.surfaceflinger)
ipc=$(service check SurfaceFlinger 2>/dev/null)
case "$ipc" in 'Service SurfaceFlinger: found') ipc=1;; 'Service SurfaceFlinger: not found') ipc=0;; *) ipc=unknown;; esac
ks=unknown
if response=$(service check android.system.keystore2.IKeystoreService/default 2>/dev/null); then
    case "$response" in
      'Service android.system.keystore2.IKeystoreService/default: found') ks=1;;
      'Service android.system.keystore2.IKeystoreService/default: not found') ks=0;;
    esac
fi
# Node visibility is positive evidence only. SELinux can hide an existing node.
qnode=unknown; cnode=unknown
[ -c /dev/qseecom ] && qnode=1
[ -c /dev/citadel0 ] && cnode=1
listeners=unknown
if registered=$(getprop vendor.sys.listeners.registered 2>/dev/null); then
    case "$registered" in 1|true) listeners=1;; 0|false) listeners=0;; esac
fi
km40=unknown; km41=unknown
if [ "$(getprop hwservicemanager.ready 2>/dev/null)" = true ] &&
   command -v /system/bin/flame-v18-hidl-list >/dev/null; then
    # A platform-image diagnostic, if provided, reads only IServiceManager::list().
    # Do not use lshal: its per-service get() can start a lazy HAL.
    if km=$(timeout -s KILL 1 /system/bin/flame-v18-hidl-list 2>/dev/null); then
        case "$km" in
          'FLAMEKMLIST1 0 0'|'FLAMEKMLIST1 0 1'|'FLAMEKMLIST1 1 0'|'FLAMEKMLIST1 1 1')
            km40=${km#FLAMEKMLIST1 }; km40=${km40% *}; km41=${km##* };;
        esac
    fi
fi
home=unknown; focus=unknown
if [ "$bc" = 1 ] && [ "$sf" = running ] && [ "$ipc" = 1 ]; then
    # Resolve the HOME component, and compare with an explicitly resumed activity.
    # Neither the package name nor task/window dumps ever leave the phone.
    component=$(cmd package resolve-activity --brief --user current -a android.intent.action.MAIN -c android.intent.category.HOME 2>/dev/null | tail -n 1)
    case "$component" in
      android/*ResolverActivity|com.android.intentresolver/*) ;;
      */*) home=$(dumpsys activity activities 2>/dev/null | awk -v want="$component" '
          function norm(s,p) { p=index(s,"/"); if (!p)return "";
            if(substr(s,p+1,1)==".")return substr(s,1,p) substr(s,1,p-1) substr(s,p+1);
            return s }
          /topResumedActivity[=:][ ]*ActivityRecord/ {
            for(i=1;i<=NF;i++)if($i ~ /^[A-Za-z0-9_.$]+\/[A-Za-z0-9_.$]+$/) {
                seen=1; if(norm($i)==norm(want))found=1
            }
          }
          END { if(found)print "1"; else if(seen)print "0"; else print "unknown" }')
        # Window focus is separate: HOME can be resumed behind the keyguard.
        focus=$(dumpsys window displays 2>/dev/null | awk -v want="$component" '
          function norm(s,p) { p=index(s,"/"); if(!p)return "";
            if(substr(s,p+1,1)==".")return substr(s,1,p) substr(s,1,p-1) substr(s,p+1);
            return s }
          /mCurrentFocus=Window\{/ {
            seen=1; for(i=1;i<=NF;i++){
              t=$i; sub(/\}.*$/,"",t); if(index(t,"/") && norm(t)==norm(want))matchhome=1;
            }
          }
          END { if(matchhome)print "1"; else if(seen)print "0"; else print "unknown" }');;
    esac
fi
printf 'V18LIVE boot=%s sf=%s binder=%s home=%s focus=%s zygote=%s anim=%s qsee_node=%s citadel_node=%s keystore_binder=%s listeners=%s km40_default=%s km41_strongbox=%s\n' \
    "$bc" "$sf" "$ipc" "$home" "$focus" "$(state init.svc.zygote)" "$(state init.svc.bootanim)" "$qnode" "$cnode" "$ks" "$listeners" "$km40" "$km41"
'@
    $line=Invoke-FlameShell $AdbPath ($body.Replace('@RUN@',$RunId))
    if (!$line) { return }
    $line=$line.Trim()
    $state='(?:running|stopped|restarting|stopping|unknown)'
    $flag='(?:0|1|unknown)'
    if ($line -cmatch "^V18LIVE boot=$flag sf=$state binder=$flag home=$flag focus=$flag zygote=$state anim=$state qsee_node=$flag citadel_node=$flag keystore_binder=$flag listeners=$flag km40_default=$flag km41_strongbox=$flag$") { return $line }
}
