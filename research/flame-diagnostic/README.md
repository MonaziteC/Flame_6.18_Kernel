# Flame V19 diagnostic RAM boot

Unlocked Pixel 4 flame, active slot b only. Keep all files together beside Windows platform-tools. Run powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\Probe.ps1 -Boot
USB reserved for CDC during diagnostic boot. No ADB. Collect boot-v19-*.log, and usb.log if no frames. The host stops after 150s, phone does not automatically stop. This boots the installed OS which can write data. No flashing or formatting.

Fields are boot UUID, uptime, process IDs by exact comm (zero means no matching sample), then cumulative kernel message substring counts m0..15 in stream.h declaration order. Counts are mentions, not failure codes. Short processes can be missed. No raw messages transmitted. USB ownership differs from normal boot and Android can still disconnect the gadget. Does not verify HAL operations or desktop.
