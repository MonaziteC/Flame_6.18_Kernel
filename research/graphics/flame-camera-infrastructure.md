# Flame normal RGB camera: SM8150 CAMSS/CCI foundation

Baseline: Flame eda2fbeb48e0b25a10488ad10010caa8db62f167, ACK
3dd93d5f1d922d5aa97103f2322c46b724c62e17. This is an inactive hardware
infrastructure update, **not confirmation that cameras function**. The three
new SoC CAMSS/CCI nodes remain disabled and no image sensor is instantiated
in the board DT. No access policy, protected component, or user permission
is changed.

## Sources and changes
The SM8150 CAMSS v2 series dated 2026-11-06 is explicitly based on the
existing Gen2 CSI and VFE 17x architecture; its author tested ordinary
IMX363/IMX481/IMX520 capture on Pixel 4. The series does not include board
wiring or sensors. v3 moved CSIPHY into a newer separate PHY architecture;
the older v2 is used as the coherent fit for the existing ACK 6.18 integrated
CSIPHY code, not claimed as upstream-merged.
https://lore-kernel.gnuweeb.org/linux-i2c/20261106-sm8150-v7.4-rc1-camss-v2-0-39ee37787b00@andrewgigena.dev/

0025a imports its bindings, disabled SoC device descriptions and SM8150
driver resource data. The 6.18 regulator API takes supply names and uses the
existing regulator framework; no new regulator programming or guessed
board constraints. The lite clock fix is scoped to SM8150's two actual lite
clock names. No global IOMMU changes.

0025b incorporates the ordinary Sony IMX363 sensor implementation from
Pixel 4 XL reference camera patches 009–012 (tag v0.2.3). It keeps the
tested sensor's existing register table and adds explicit clock acquisition,
supported input clock validation, clock-enable failure rollback and endpoint
cleanup. It is built but not connected to any board node. Do not copy
XL board wiring or proprietary tables for other sensors to Flame without proof.
https://github.com/HemangKumawat/omarchy-mobile-coral/tree/v0.2.3/kernel/patches/camera

Official stock Flame board camera source is available:
https://android.googlesource.com/kernel/msm/+/refs/heads/android-msm-coral-4.14-android13/arch/arm64/boot/dts/google/sm8150-flame-camera-sensor.dtsi
It identifies the normal rear camera's CCI/PHY and board power wiring,
including an eight-rail MAX77826 dependency, and uses a 24 MHz sensor clock.
The downstream sensor description is not a mainline media graph and does not
by itself specify the complete compatible sensor I2C address, MIPI lane
mapping, polarity, power sequence and Linux regulator wiring. A same-device
mapping review for these is still required before activating any node. The
public same-family reference driver and stock description justify this
foundation, not enabling the camera on an unverified power configuration.

## Independent checks
- Five target ARM64 clang object compilations passed with the existing ACK
  generated headers and ARM64 Kbuild command flags: CAMSS core, VFE,
  CSIPHY, CCI, and IMX363. The last received the two build-time CCI defines
  that its Kconfig selects; a real integrated Kconfig/link build must still
  verify this. No full image compiled in this task.
- Existing project 0017 DTS change followed by the camera DTS change applied
  cleanly to the pinned source. The actual eda2fbe board DTS was preprocessed
  and DTC compiled; baseline and candidate both have 25 existing DTC
  warnings, no new warning. Original scripts/check-dtb.sh passed.
- Readback of compiled DTB proved CAMSS and both CCI nodes disabled. All 26
  clock names required by the driver are present among the DTB's 27 names;
  all 12 register/IRQ names, four interconnects, three power domains and
  both CCI fallback compatibles agree.
- Historical camera service startup alone is not capture evidence. No
  camera request or image capture was performed; Android's actual vendor
  camera HAL compatibility remains untested. Kernel node enumeration does
  not establish Camera2 operation.

Next real test needs exact ordinary RGB sensor board graph and confirmed
regulators, then an isolated, explicitly authorized foreground camera
test with normal Android camera permissions and privacy controls. Keep
security/biometric/IR components unmodified; no background capture or
permission exceptions. Only then consider moving the ordinary camera red
item toward green.
