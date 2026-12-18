# Pixel 4 V13 / Android PID 1

Experimental RAM boot for unlocked Pixel 4 (flame), active slot B, PixelOS 17. Extract next to fastboot.exe, start in stock bootloader fastboot and run

    powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\Probe.ps1 -Boot

No flash or slot switching. This boot tries the installed system's init with selinux_setup as PID 1. Temporary data and metadata are lost on restart. The stock system partition files are used read-only. This is a custom RAM boot and is outside normal stock boot verification. Use only your own trusted installation.

No scheduled reboot after handoff. A failure may cause reboot, a blank screen or a hang. Hold power for about 30 seconds to force a restart if stuck or overheating. Do not leave unattended. USB may disconnect when Android takes over. The Windows capture timeout only ends logging. Review boot-v13-*.log for sensitive data before sharing.

The CI init fixture checks PID, arguments, mount flags, the temporary mount list and storage guard. It does not run Android. Original vendor graphics libraries may not work with the mainline DRM driver. No claim of working graphics, telephony, charger management or a working launcher.

V13 forwards early stderr to the kernel log and tests the ELF interpreter before handoff. A previous line is a retained ramoops entry. Stage 0 means PID 1 was not observed by the reader, 1 means init was observed and 2 means its second_stage argument was seen. Silence does not prove a crash. A kernel panic can hold the screen for 30 seconds. Review the log before sharing.

V13 prefers the installed system-as-root layout when all required mount points exist. If Android rebooted, run LastBoot.ps1 in the platform-tools directory before another boot. Requires one authorized adb device. Only matching crash lines are saved locally. The previous crash log may be unavailable.

V13 retains kernel feeding for a running boot watchdog until userspace claims it. No /dev/watchdog takeover. An early normal PID1 restart request may display a ten-second report. Photograph the final screen. A hard reset may not produce a report. A watchdog boot reason alone does not identify the cause.

V13 mounts cgroup2 before Android init and prepares system and apps. The CI fixture mounts the hierarchy again and verifies child process migration under UID 0, 1000 and 10123. This does not prove Android services have started. Legacy schedtune may still log warnings.
