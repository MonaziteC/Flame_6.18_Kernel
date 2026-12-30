# Flame USB and DP experiments

Internal source only. Base 70437546cc683c32dd523b89360d89253060086a, ACK 3dd93d5f1d922d5aa97103f2322c46b724c62e17.
The unmodified board path uses the pre-experiment DTS from 58420fc. Its peripheral check stays mandatory.
The OTG change in 7043754 failed that check locally. No boot, security, graphics, Android desktop or physical port signoff.

| Build | USB data | Power | DP |
| --- | --- | --- | --- |
| ss | fixed peripheral, 5 Gbit/s ceiling, physical USBIN worker | sink | disabled |
| dock | TCPM / DWC3 role switch, powered partner required for host | sink | disabled |
| dp | dock plus QMP mode and orientation switching | sink | assignment D, two lanes, preserves USB3 |

[Floral USB reference](https://github.com/LineageOS/android_kernel_google_msm-4.14/blob/lineage-24.0/arch/arm64/boot/dts/google/sm8150-floral-usb.dtsi)
caps the primary controller at super-speed and uses a sequenced external boost with charger coordination.
Do not assume PM8150B VBUS alone implements that path. No source PDO, boost GPIO or charger register changes.
A powered partner must support data role swap for host operation. Ordinary unpowered adapters are out of scope.

## Reproduction

Use a separate ACK checkout with the project's normal board dependencies. On clean ACK apply
ack-usbin-base.patch first. It reproduces the existing local Flame read-only provider and HS session driver.
Skip that patch on an integrated tree which already has both. Then apply ss-session.patch with git apply.
The latter preserves the HS selector, updates SS lane power present under the existing runtime PM vote and
excludes role switching. Merge usb.config after the board config and run olddefconfig before compiling.
The helper checks the merged config and only builds DTBs. It does not apply patches or rebuild the kernel.

From repository root, with common and out/.config pointing at that checkout and build:

```sh
bash research/flame-usb/build.sh common out/.config
python3 research/flame-usb/test.py common/drivers/usb/dwc3/dwc3-qcom-legacy.c out/usb-lab
```

An integrated board DTS and an output directory may be passed as arguments 3 and 4.
Use only with the read-only PM8150B provider, never a second SMB5 owner.
The generic board path remains unchanged for normal builds. Experimental DTBs need symbols for verify.py.
The dock and dp trees omit the fixed UDC worker phandle so TCPM alone directs data role changes.

## Offline evidence and unresolved points

Local merged config SHA256 a8edc03c4aba68da574172843fcbf49fb559ca50089d97a1b6723fd86a80d8e5.
This differs from the published F12 config. No claim of F12 binary equivalence.
Both patches applied in sequence to clean ACK source files, matching the local modified glue byte for byte.
Recompiled ten ARM64 objects using local Kbuild flags (USBIN, DWC3 legacy glue and DRD, QMP combo,
TCPM, PMIC controller/port/PD PHY, DP Alt Mode and MSM DP panel). No full kernel link.
Three profiles passed dtc graph checks and DTB readback against repository and local integrated board sources.
Host tests cover 65536 register patterns with both VBUS states, all 16 event combinations and seven negative DT cases.

The earlier QMP crash lacks a trace. Confirm both plug orientations, 5000 Mbit/s enumeration, physical
disconnect/reconnect and suspend/resume before enabling dock. Confirm negotiated data swap and host teardown
without sourcing VBUS. For DP check actual SBU/AUX routing, HPD, DPCD, EDID, link training and display output.
The connector graph cannot prove these board connections. Assignment C/E-only sinks are excluded because
ACK qmp_combo_typec_mux_set decrements usb_init_count on DP-only entry while qmp_combo_usb_exit can
also decrement it on consumer teardown. Verify that sequence and forced reinit error handling before widening modes.
