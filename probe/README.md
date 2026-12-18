# Pixel 4 Flame V18 · PixelOS 17 Android startup

Unlocked small Pixel 4, active slot B only. Extract next to fastboot.exe. In original bootloader fastboot run

    powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\Probe.ps1 -Boot

Keep USB connected. The boot console reserves CDC for this test. Probe.ps1 saves selected kernel and Android init messages to boot-v18-*.log for up to five minutes. Ctrl+C ends PC capture. No ADB during capture. Logs may contain device information. Review before sharing.

Temporary U-Boot and Linux. No flashing or slot switches. Uses read-only system mounts and temporary data and metadata. No scheduled reboot. Hold power for about 30 seconds if stuck or overheating. Do not leave unattended. LastBoot.ps1 can check for retained logs after reboot with authorized ADB. Review logs before sharing.

ARM64 CI uses synthetic partitions and a fixture instead of PixelOS. Desktop startup and hardware support remain unverified.

V18 keeps the four active read-only DM mappings under their Android slot names. The kernel repeats the first shutdown context when visible. No desktop or graphics validation on hardware yet.

Citadel SPI and UAPI adapted from https://android.googlesource.com/kernel/msm/+/refs/heads/android-msm-coral-4.14-android13/ (drivers/misc/citadel-spi.c, include/uapi/linux/citadel.h, arch/arm64/boot/dts/google/sm8150-floral-citadel.dtsi). Hardware not validated. Qualcomm QSEECom userspace compatibility remains unresolved.

RAM-only floral init changes defer IPA and display calibration until their real readiness properties. qseecomd restarts are spaced out. No success properties are forged. StrongBox readiness is still required.

