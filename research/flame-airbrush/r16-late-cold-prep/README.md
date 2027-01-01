# R16 Airbrush late-only cold PMIC identification (research source, NOT release)
 
This patch is based on the exact reviewed R15 source preimages in
`BASE-SHA256SUMS`. It addresses the architectural problem that R15 accepted
only firmware-retained stock pin configuration without applying the original
PMIC owner's stock configuration. It is not a claim of chip identification,
accelerator inference, PCIe enumeration, Airbrush DDR/DMA, Face Unlock or HDR+.

## Boot isolation and one-shot ownership

Ordinary GENI firmware, native DMA support, clocks, resource and probe
behavior are restored. An exact marked SE18 records a FIFO capability token
only if original resident firmware is I2C and the hardware FIFO is usable.
No PIO-only mode change occurs at boot. The I2C child template is statically
**disabled**, so no I2C client or custom GPIO/SPMI managed link exists at
boot. A normal tree without the marker and disabled template registers no
experiment interface or driver. The marked experiment has a pure scoped
lifetime/OF guard and passive metadata interface; physical work remains
explicit. This reduces newly boot-active variables but does not prove the
cause or resolution of prior instability.

The immutable template admits only compatible, disabled status, reg 0x66
and four exact GPIO phandles (plus the standard synthesized node name);
no pinctrl/default/PM domain/regulator/IRQ or child. Read-only preflight
observes all pad fields without allocating any GPIO, client or transfer.
Explicit privileged one-shot uses the existing boot/PM/OF/lifetime guard to
create the real reserved-address client, compare against the immutable
pre-bind snapshot, claim exactly the four pins, prepare reviewed stock
configuration, read and restore. Client is removed on a verified cold
termination, including ordinary failure; ambiguous ownership/rollback
quarantines instead. Post-unregister passive inspection proves equality
against pre-bind state. Same-boot Venus admission is irreversible and
mutually exclusive with uncertain Airbrush operation.

Only the current task, exact adapter and exact local message array token
may use addr66 on the marked bus; absent FIFO capability also denies it.
The fixed two 1-byte messages (register 0x00, byte-data read equivalent)
are checked natively, below the native FIFO DMA threshold. Live original
protocol and FIFO availability are rechecked immediately before transfer.
No modified generic controller behavior for other addresses/controllers.
There are no arbitrary PMIC register queries, writes or userspace bus
interfaces; the read-only snapshot covers only fixed known pad fields.

## Original board contract and rollback

Google Floral stock source (6ef255005ceaae118d35fba8585de7ba1d4d5efb
sm8150-floral-airbrush.dtsi, sm8150-floral-pcie.dtsi and S2MPG01 core):
TLMM29 PON GPIO 2mA bias disabled; GPIO41 INTB input, 2mA pull-up;
PM8150L GPIO11 PMIC READY normal input VIN1 (1.8V) no bias;
PM8150L GPIO2 PERST active-low, normal, pull-down. GPIO1 FW_PATCH
state-machine signal is observed but never driven. OEM does not
specify reset drive or VIN; keep a measured supported source and
normal CMOS nonzero strength instead of inventing one. The code does
not touch camera GPIO102, PCI/PHY, accelerator rails/registers, firmware,
DDR, DMA or SoC execution. Power-on PMIC defaults are not measured
internal rail qualifications.

Native PON is eligible only with GPIO mux, known no-pull/pull-down,
actual low sample and low latch. Claim all pins ASIS; prove full original
configuration after claims, including on partial failure. Native TLMM
sets output latch LOW before enabling output, then stock drive/bias
under provider lock. INTB must already be input and is never driven.
PMIC snapshot covers exact documented LV/MV input/output/source/drive/
VIN/pull/enable/status/type/subtype fields. Unsupported, active high,
alternate/analog, DTEST or unknown configuration stops before any PON.
Native provider changes only exact reviewed mode/VIN/pull/master-enable
fields, not output source/buffer/strength. It rechecks the entire
working snapshot immediately before AND after each field mutation,
with independent raw no-cache register readback. Any drift stops;
known safe partial preparation may roll back, otherwise quarantine.

Before and after the two fixed ID reads, native READY and PON proofs
remain mandatory. One power attempt only; PON-low and READY-low are
verified before restoring each original configuration. If returning
PON to prior input exposes high/floating signal, attempt containment
by reasserting exact owned PON output low; never report that as successful
restoration. Preserve known owned resources and quarantine on ambiguity.
No byte published until original physical fields and post-teardown
snapshot verified. Emergency reset/power loss/hung hardware remain
outside software proof; software pad status is not a voltmeter.

Actual DT reference structural verification permits exactly four changes:
SE18 old PIO property removed, late-ID marker added, owner status
disabled, INTB phandle GPIO41 added. All other nodes/properties identical.
The known alternate SPI9/UART9 INTB and SPI15 PON are disabled and
frozen narrowly, not their unrelated siblings. GPIO supplier paths,
GCC/GPI/SMMU/RSC/clock/IRQ/CPU-domain lifetime protections remain.
Venus target remains disabled for independent later claimed enumeration;
no auto enable.

## Reproducibility and limits

`apply_exact_patch.py --ack <R15-source>` verifies six exact preimages,
applies seven paths with zero fuzz into isolated modified/ tree; never
edits supplied source. Optional `generate.py --ack <R15-source>` reproduces
source patch from reviewed source fragments. `compile-isolated.py` reuses
actual R15 compiler command lines with explicitly supplied source/out and
early external GENI command-file paths, writing isolated objects only.
`build_late_dtb.py` validates pinned build DT and writes a separate offline
candidate DT (not a runtime device copy). No binary or DTB distributed in
this source checkpoint.

Five actual ARM64 source objects compiled under the exact existing R15
Kbuild commands: native TLMM, native SPMI GPIO, late cold owner, lease and
external GENI. Host fixtures exercise extracted actual implementation
bodies (all supported configuration combinations, fail-before and after
each mutation, native claim/restoration failures, input-float containment,
one-shot owner/teardown failures, exact token/shape denial, frozen OF
predicate) and zero-fuzz patch/independent exact DT equality. Independent
review covered dynamic OF, native provider ownership/fields, lifecycle,
rollback, disabled template matching and transfer scope.

These are compile + local software tests, NOT full linked R16 kernel or
module ABI/BTF proof, runtime lockdep, electrical verification or actual
phone execution. Full new kernel + all matching modules, export CRCs
(including new native GENI token export), initramfs and vendor consistency,
boot/RAM lock audit and runtime eligibility must precede any delivery.
Do not present this source as a ready test image or successful hardware ID.
