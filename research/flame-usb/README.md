# Flame USB and DP experiments

Internal source only. Base 70437546cc683c32dd523b89360d89253060086a, ACK 3dd93d5f1d922d5aa97103f2322c46b724c62e17.
The unmodified board path uses the pre-experiment DTS from 58420fc. Its peripheral check stays mandatory.
The OTG change in 7043754 failed that check locally. No phone boot, security, graphics, Android desktop or physical port signoff.

| Build | USB data | Power | DP |
| --- | --- | --- | --- |
| ss | fixed peripheral, 5 Gbit/s ceiling, physical USBIN worker | sink | disabled |
| dock | TCPM / DWC3 role switch, powered partner required for host | sink | disabled |
| dp | dock plus fixed split lane layout | sink | assignment D, two lanes, preserves USB3 |

[Floral USB reference](https://github.com/LineageOS/android_kernel_google_msm-4.14/blob/lineage-24.0/arch/arm64/boot/dts/google/sm8150-floral-usb.dtsi)
caps the primary controller at super-speed and uses a sequenced external boost with charger coordination.
Do not assume PM8150B VBUS alone implements that path. No source PDO, boost GPIO or charger register changes.
A powered partner must support data role swap for host operation. Ordinary unpowered adapters are out of scope.

## Reproduction

Use a separate ACK checkout with the project's normal board dependencies. On clean ACK apply
ack-usbin-base.patch first. It reproduces the existing local Flame read-only provider and HS session driver.
Skip that patch on an integrated tree which already has both. Then apply ss-session.patch with git apply.
The latter preserves the HS selector, updates SS lane power present under the existing runtime PM vote and
excludes role switching. Apply qmp-dp.patch next. Merge usb.config after the board config and run olddefconfig before compiling.
The helper checks both session and QMP patches plus the merged config and only builds DTBs. It does not apply patches or rebuild the kernel.

From repository root, with common and out/.config pointing at that checkout and build:

```sh
bash research/flame-usb/build.sh common out/.config
python3 research/flame-usb/test.py common/drivers/usb/dwc3/dwc3-qcom-legacy.c out/usb-lab
python3 research/flame-usb/test-switch.py common
# Optional local CI fixture. Paths refer to a prepared V18 test environment.
python3 research/flame-usb/test-xhci.py out/arch/arm64/boot/Image vm/ramdisk.gz vm/scratch.raw out/usb-lab/xhci.log
```

An integrated board DTS and an output directory may be passed as arguments 3 and 4.
Use only with the read-only PM8150B provider, never a second SMB5 owner.
The generic board path remains unchanged for normal builds. Experimental DTBs need symbols for verify.py.
The dock and dp trees omit the fixed UDC worker phandle so TCPM alone directs data role changes.

## QMP and main link changes

Flame on the SM8150 combo PHY selects USB-only for ss and dock. When the port 2 remote
DP controller is enabled, the PHY selects a fixed USB3 plus two-lane DP layout. Only
assignment D is accepted. Safe and USB notifications keep the layout. This avoids
the ACK DP-only path changing usb_init_count independently of consumer init and exit.
USB and AUX retain their common clock and regulator votes during a polarity change.
A live DP link rejects polarity changes. A failed PIPE restart attempts one restoration.
If restoration also fails, the consumer still owns its reference but PIPE is off.
The next orientation callback may retry. Exit skips a second clock disable.

The optional patch also changes shared QMP DP and MSM DP error paths. It propagates
clock, SerDes, training preparation and PHY setup errors. The display controller tracks
its PHY power reference and drops it on downstream failures. Keep this patch outside
the production series pending device validation. Other boards have not been tested.

## Validation and remaining limits

See [offline test record](offline.md). The older QMP crash lacks a trace. Start with ss only.
Confirm a known 5 Gbit/s host and cable, both plug orientations, a stable ADB data transfer,
physical disconnect/reconnect, USB2 fallback and suspend/resume before enabling dock.
Stop on a watchdog reset, unrecoverable ADB loss, unexpected VBUS sourcing, PHY timeouts
or SMMU faults. Keep the original USB2 RAM image and pstore available for recovery.
Check negotiated data swap and host teardown without sourcing VBUS before testing DP.

[Floral display DTS](https://github.com/LineageOS/android_kernel_google_msm-4.14/blob/lineage-24.0/arch/arm64/boot/dts/google/sm8150-floral-display.dtsi)
disables sde_dp and omits it from mdss_mdp connectors. This leaves the physical path
unconfirmed. Require an externally powered, assignment D capable dock and independent
evidence of HPD, AUX, DPCD, EDID, training and display output. Do not infer PCB continuity
from SoC support or switch registrations. No speculative SBU GPIO, VBUS or four-lane changes.
