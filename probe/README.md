# Pixel 4 Flame V15 · PixelOS 17 Android startup

Unlocked small Pixel 4, active slot B only. Extract next to fastboot.exe. In original bootloader fastboot run

    powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\Probe.ps1 -Boot

The early serial console closes before mount-android. No logger remains in the Android process tree. A missing early log does not prove a boot failure. Watch the phone for V15 t= lines with sampled process IDs. Zero means no matching process name at that instant. PID changes can indicate restarts. Capture the screen if startup stops. An Android-requested early restart may show a brief error summary.

Temporary U-Boot and Linux. No flashing or slot switches. Uses read-only system mounts and temporary data and metadata. No scheduled reboot. Hold power for about 30 seconds if stuck or overheating. Do not leave unattended. LastBoot.ps1 can check for retained logs after reboot with authorized ADB. Review logs before sharing.

ARM64 CI uses synthetic partitions and a fixture instead of PixelOS. Desktop startup and hardware support remain unverified.

V15 keeps the four active read-only DM mappings under their Android slot names. The kernel repeats the first shutdown context when visible. No desktop or graphics validation on hardware yet.
