# Flame QSEECom compatibility gate

This is a host-only check, not a driver or a claim of a boot fix. It does not
open any device, execute a secure request, register a fake HAL, or change init,
storage, firmware authentication or SELinux. Keep the real
`exec_start wait_for_strongbox` in the Android boot path.

## What blocks boot

The [PixelOS 17 device source][pixelos] starts vendor.qseecomd, the default
Keymaster 4.0 HAL, then citadeld and the Citadel HAL. Its
[wait_for_strongbox.cpp][wait] requires a real TEE and a real StrongBox
Keymaster v4 before post-mount actions can proceed. The [vendor manifest list][blobs]
includes both HALs and 32/64-bit QSEECom libraries. Presence of both libraries
does not identify the live daemon's ELF class. Keep compat support until the
target vendor binaries and all relevant callers have been checked. Display
processes can start before this wait, so a Keymaster timeout is not itself an
explanation for an HWC crash.

## Candidate inputs

- **Google Pixel 4 Android 13/4.14**, [kernel/msm 6ef2550][coral].
  Baseline: `include/uapi/linux/qseecom.h`. This is the published device UAPI
  baseline, not an analysis of proprietary PixelOS vendor binaries.
- **Google Pixel Watch Android 5.15**, [securemsm dcea3cb][watch] and companion
  [kernel/msm f8dc9d6][watch-kernel]. Use kernel `include/uapi/linux/qseecom.h`
  for the public ABI, module `qseecom/qseecom.c` for the driver. It has both
  `unlocked_ioctl` and a separate AArch32 compat dispatcher. The module still
  depends on downstream ION, QTEE secure memory sharing, mem-buf ownership
  management, Qualcomm SCM and associated board wiring.
- **OnePlus SM8650 Linux 6.1.141**, [kernel b2696d4][oneplus-kernel] and
  [vendor modules c951f93][oneplus]. Under
  `vendor/qcom/opensource/securemsm-kernel` use
  `include/uapi/linux/qseecom_api.h` with its adjacent `qseecom.h`, and
  `qseecom/qseecom.c` for the driver. The driver file-operations table has no
  `compat_ioctl`. Its build only selects the full QSEECom module for listed
  downstream SoCs, not for every 6.1 board. It still needs downstream QTEE,
  SCM, and memory ownership providers.
- **Current Flame ACK 6.18**, [kernel/common 3dd93d5][ack].
  Its `qcom_qseecom.c` registers an in-kernel UEFI auxiliary client, not the
  Android listener character-device ABI. `CONFIG_QCOM_QSEECOM` alone cannot
  create a compatible `/dev/qseecom`.

## Reproduce

Fetch those verified public inputs to an isolated directory; no vendor image
or key material is needed. From the project checkout, use target compilers for
both pointer widths (cross GCC defaults; linker/sysroot libc is not used):

```sh
python3 probe/qseecom-abi-audit.py \
    --legacy /src/coral/include/uapi/linux/qseecom.h \
    --candidate /src/watch-kernel/include/uapi/linux/qseecom.h \
    --driver /src/watch-module/qseecom/qseecom.c \
    --kernel /src/ack \
    --config kernel/artifacts/flame.config \
    --symvers kernel/artifacts/Module.symvers \
    --dtb artifacts/probe.dtb
```

Repeat with the OnePlus header/driver. Use the **target build's**
`.config`, `Module.symvers` and DTB, not its candidate source kernel's copies.
The gate compiles 94 comparisons per ABI: transfer/listener ioctl encodings,
member offsets/sizes, and structure sizes/alignments. It also identifies
specific source prerequisites missing at the import surface. A driver with
split translation units still needs a real ACK build and modpost; the static
audit only tracks selected external families used by candidates, not every
possible reference. Passing the audit does not prove a service works on real
secure firmware.

Suggested build acceptance order: exact exported-provider closure and
devicetree, authenticated firmware and effective SELinux, successful real
qseecomd listener setup, TEE and StrongBox discovery, then completed Android
boot. Do not remove the last four checks to make the first two pass.

[pixelos]: https://github.com/its-hecker/pixelos_android_device_google_coral/blob/86de5f048b6f1a3ba3ef723aee2b9446dd872601/init/init.hardware.rc
[wait]: https://github.com/its-hecker/pixelos_android_device_google_coral/blob/86de5f048b6f1a3ba3ef723aee2b9446dd872601/keymaster/wait_for_strongbox.cpp
[blobs]: https://github.com/its-hecker/pixelos_android_device_google_coral/blob/86de5f048b6f1a3ba3ef723aee2b9446dd872601/coral/proprietary-files-vendor.txt
[coral]: https://android.googlesource.com/kernel/msm/+/6ef255005ceaae118d35fba8585de7ba1d4d5efb/include/uapi/linux/qseecom.h
[watch]: https://android.googlesource.com/kernel/msm-modules/securemsm/+/dcea3cb53d2e4950ae7afe99afc8754077f7453f/
[watch-kernel]: https://android.googlesource.com/kernel/msm/+/f8dc9d627dcc7f9986b985dc9257432ea52078a9/include/uapi/linux/qseecom.h
[oneplus]: https://github.com/OnePlusOSS/android_kernel_modules_and_devicetree_oneplus_sm8650/tree/c951f93ec63fbee49d468ee2f9d93ac0e807da67/vendor/qcom/opensource/securemsm-kernel
[oneplus-kernel]: https://github.com/OnePlusOSS/android_kernel_oneplus_sm8650/blob/b2696d4a2bda11cb74de35f839ef0cf6ccc1b9cb/Makefile
[ack]: https://android.googlesource.com/kernel/common/+/3dd93d5f1d922d5aa97103f2322c46b724c62e17/drivers/firmware/qcom/qcom_qseecom.c
