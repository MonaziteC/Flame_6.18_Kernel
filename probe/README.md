# Pixel 4 Flame V8 GPU

Experimental Linux 6.18 RAM boot for unlocked Flame on active slot B. No Android desktop or GPU-accelerated UI. The CPU dashboard uses /dev/fb0 when a compatible framebuffer exists. GPU identifier 640 means the MSM driver returned that identifier. GPU firmware OK only records staging from vendor. QEMU uses synthetic files.

Extract beside fastboot.exe. Start at original bootloader fastboot.

    powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\Probe.ps1 -Boot

Reboots after about 60 seconds in Linux. If frozen or overheating hold power to reboot. Do not flash. Keep probe-v8-*.log. Do not switch slots or erase data.
