# USB lab offline run, 2026-12-30

The local integrated ACK tree at 3dd93d5f1d922d5aa97103f2322c46b724c62e17 includes existing
board changes. Only the USB and DP patch series was applied for this run. No vendor changes.
The pre-change local Image is the control. Neither image is identified as a published F12 kit.
Incremental Kbuild completed a full ARM64 Image link including MODPOST, BTF, kallsyms and final objcopy.
The embedded config matched the merged config below. The previous run before Kconfig refresh
used a8edc03c4aba68da574172843fcbf49fb559ca50089d97a1b6723fd86a80d8e5.

## SHA-256

```
9593a3513a4ae4f473596b3e2d0238891e773270404243048fa8889ad8658cb7  usb/orig/Image
db8ecd71f57e53c8ad13dc7d0c7ee0b55ae48502271b3bebbd3d320916ee806b  usb/Image
a443971b11c758ff10c6abff660d82165e8fbc74f3a3a223744b3f1e8cdaa0b1  vm/ramdisk.gz
4992669db1da05ef167e953b0d6f8da6c4bb169caab3f92d21a8ef61028246fe  vm/scratch.raw
abc7b67d76e8b889464578f990ef6f218b23591c3a1bacb2748d21e075408e55  usb/research/flame-usb/ss-session.patch
d85e2b871eb2136f94307a503b666c43d0fedfdfa4ec48abc953a8fede075a74  usb/research/flame-usb/qmp-dp.patch
435c21c57f2e9a81a22722de42de8eb83252e40fe03d3dfd324acaf6bc790a27  common/arch/arm64/boot/dts/qcom/sm8150-google-flame.dts
d15da3593497ce256701b2a757a79f997d28f329158ac25f5331c3c52e1d407c  repo/phone-out/.config
237e3acdc8a5def549f3ac8f01d737fbae7d7df737ae911b7bfe2dd980e94b96  usb/out/live/baseline.dtb
9832617cd4455d119038a787cdd8cafb6b5ce36053ea91a4acb59a5e0febc65b  usb/out/live/ss.dtb
f29b42cda31a7d04bfc30f16e7425b03bbfc7e595e129301be3f8b7caef4bc4d  usb/out/live/dock.dtb
eacf55e9e4376dddd64c42ddd38aa9f05b2b0fefa0c5c80c5c3887f7111351c2  usb/out/live/dp.dtb
```

## Checks

- ss, dock and dp passed graph validation and readback on both the repository and local board trees.
- The host harness rejected seven corrupted DTBs and exercised 65,536 input words for both session states.
- The UBSan harness used the patched C bodies and mock registers for 10,000 flips, failed restore and retry,
  exit with PIPE already off, mode rejection, PHY timeout, link clocks and OPP unwind.
- QEMU 10.0.13 virt used the same fixture, RAM disk, USB storage and xHCI controller with both kernels.
  The input disk stayed unchanged. Both reached the fixture reboot without Oops, panic or CPU warning.
  Both logged regulatory.db absence, flamelog signature failure, duplicate registrations of max1720x,
  qcom-tsens, pm8941-pwrkey and rtc-pm8xxx, and a successful explicit linker fallback.
- QEMU uses its own virt DT. It exercises the generic USB host stack, not the phone DTBs,
  DWC3 peripheral, SM8150 QMP, TCPM, display, Android desktop, audio or physical bus speed.

## Selected serial events

control2

```text
[   12.611410][    T9] usb 2-2: new SuperSpeed USB device number 3 using xhci_hcd
[   13.742373][   T13] sd 1:0:0:0: [sdb] Attached SCSI disk
[   13.801304][    T9] usb 2-2: USB disconnect, device number 3
[   14.159391][    T9] usb 2-2: new SuperSpeed USB device number 4 using xhci_hcd
[   15.308732][   T48] sd 1:0:0:0: [sdb] Attached SCSI disk
[   15.328633][    T9] usb 2-2: USB disconnect, device number 4
[   34.088569][    T1] V18 CI FIRMWARE FSTAB OK
[   34.105391][    T1] V18 CI DM NAMES OK
[   34.361601][    T1] V18 CI CGROUP MIGRATION OK
[   34.364293][    T1] V18 CI PID1 HANDOFF OK
[   44.742967][    T1] reboot: Restarting system
```

candidate

```text
[    5.849025][   T10] usb 2-2: new SuperSpeed USB device number 3 using xhci_hcd
[    7.015610][   T12] sd 1:0:0:0: [sdb] Attached SCSI disk
[    7.037008][   T10] usb 2-2: USB disconnect, device number 3
[    7.450457][   T10] usb 2-2: new SuperSpeed USB device number 4 using xhci_hcd
[    8.611245][   T12] sd 1:0:0:0: [sdb] Attached SCSI disk
[    8.700111][   T10] usb 2-2: USB disconnect, device number 4
[   22.391272][    T1] V18 CI FIRMWARE FSTAB OK
[   22.405538][    T1] V18 CI DM NAMES OK
[   22.476101][    T1] V18 CI CGROUP MIGRATION OK
[   22.476826][    T1] V18 CI PID1 HANDOFF OK
[   32.742627][    T1] reboot: Restarting system
```
