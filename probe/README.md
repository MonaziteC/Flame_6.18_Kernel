# Pixel 4 Flame V16 · PixelOS 17 Android startup

Unlocked small Pixel 4, active slot B only. Extract next to fastboot.exe. In original bootloader fastboot run

    powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\Probe.ps1 -Boot

Keep USB connected. The boot console reserves CDC for this test. Probe.ps1 saves selected kernel and Android init messages to boot-v16-*.log for up to five minutes. Ctrl+C ends PC capture. No ADB during capture. Logs may contain device information. Review before sharing.

Temporary U-Boot and Linux. No flashing or slot switches. Uses read-only system mounts and temporary data and metadata. No scheduled reboot. Hold power for about 30 seconds if stuck or overheating. Do not leave unattended. LastBoot.ps1 can check for retained logs after reboot with authorized ADB. Review logs before sharing.

ARM64 CI uses synthetic partitions and a fixture instead of PixelOS. Desktop startup and hardware support remain unverified.

V16 keeps the four active read-only DM mappings under their Android slot names. The kernel repeats the first shutdown context when visible. No desktop or graphics validation on hardware yet.
