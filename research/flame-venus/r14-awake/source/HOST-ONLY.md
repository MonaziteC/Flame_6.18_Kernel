R14 awake qualification add-on for the exact Flame F25 R13 joint kernel/vendor.

Overlay only the five new files under Flame-R13 on the released R13 directory. Do not install the files as a new kit, change old scripts, reflash/reboot to use the add-on, or delete host/phone markers. In Windows platform-tools with the approved matching R13 desktop already awake and unlocked and the existing authorized root ADB ready:

powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\Flame-R13\Test-R14-Venus-Awake.ps1 -Serial FLAME618 -Reviewed

Keep phone awake and unlocked for the entire observation (at least 7 minutes), close camera/video first. Do not lock the screen to test this version; optional -ProcessedCamera only for the existing private Camera2 validation. Native 24/24 and local Codec2 24/24 results appear separately before the full SSC window ends. On STOP keep evidence ZIP, do not delete markers/retry. No automatic reflash, reboot, root, force performance state, disable SELinux, register public codec, or start camera app. An actual PM failure that predates this observation remains a known separate fault. Any NEW PM transition/failure during the covered awake run stops it; it never certifies suspend, motion, Camera HDR+, global MediaCodec, or HEVC/encoder. Do not run on an unstable/bootlooping phone.

Changes: paired original immutable R13 candidate; check actual kernel notes/board, ongoing awake/PM baseline, active sensor HAL/table/boot epoch. Separate five-file program with eight ordered nonce-backed SSC stages; native and private C2 child each re-check PM and submit a fresh guard checkpoint immediately before the real open/dispatch after preparing their files. Removed deliberate two sleep cycles and manual motion from this independent path, not from R13. Retained all physical gate/core receipts, HFI native END and separate second local C2 END, 24 graphic frame+PTS work checks and one-boot marker. Fixed two stale class names in LocalCodec2.ps1. R13 .ko files, C2 ELF and camera APK/IMG unchanged.

Build only from the released R13 archive:
python build_awake.py Flame-F25-R13-Joint-Test.zip OUT/Flame-R13
python test_awake.py Flame-F25-R13-Joint-Test.zip R13-Venus-Joint-20270102-001054-2cc268.zip /path/to/pwsh

Verified offline: exact byte generation, five PS AST parses, actual R13 before/after PM and first real dpm callback replay, new/historical failures separated, strict awake proof and END filtering, eight ordered guard transitions, each requires a fresh full poll; invalid order/sleep markers denied. Actual public entry validated R13 Common/kit/candidate/old+new helpers then rejected offline adb stub (code 93), retaining NOT_TESTED; intentional tamper rejected before adb. Runtime device/window success is untested. No hardware or Windows USB driver accessed during host review.
