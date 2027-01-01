R15 joint Airbrush + Venus/Codec2 kernel source checkpoint. WIP before
final full build, no flashable artifact, no hardware qualification.

Exact R13 F25 source preimages in JOINT-PREIMAGES. New localversion:
6.18.39-4k-g3dd93d5f1d92-dirty-f25-r15-joint. Kconfig replay verified only
new CONFIG_FLAME_ABC_COLD_ID=y; OF_DYNAMIC=y, OF_OVERLAY=n and external
GENI baseline preserved. Rebuild exact external GENI from patched source,
FTM5 from reviewed AP-PM source patch, all kernel modules against final ABI.

Cold owner preserves reviewed dc86c75a approach. Separate physical PMIC
preflight + explicit single test, never auto-power. Dedicated DT variant
protects exact suppliers before dynamic OF mutation; host/PHY disabled and
old global identify marker removed. Actual physical detection not yet
proved. No PCIe/accelerator DDR/DMA/firmware operation. See earlier cold
owner research constraints.

R15 new same-boot interlock and wake-safe operations: matched late gate
calls exported irreversible Venus claim immediately before G0; Airbrush
active/quarantine blocks admission, no Airbrush after claim, and old
unclaimed OF Venus activation refused. Gate/core/decoder begin uses
nonblocking system-transition and provider guard locks, end releases both.
A failed active stage must not be automatically retried. No permanent
normal suspend disable. Gate GREADY/GFAIL_STOP read-only concrete result;
non-secret existing immutable module parameters read-only 0444, no
runtime setters. Vendor/public service separate; not delivered here.

No prebuilt kernel/DTB, device logs, keys or user data. New source patch
and gate files supplied for reproducible code recovery. The actual image
and all early/in-tree/gate modules must still pass full linked-image,
vermagic/CRC/BTF, initramfs and final DT provenance before a test package.

Checkpoint update after actual new kernel + 108 modules build and
independent CRC/vermagic/BTF verification: source unchanged from prior
8a972c50 kernel patch and exact 90b50c2c late gate. No firmware/phone
test or final user RAM/vendor integration verification claimed here.
The historical standalone OF fixture tests dc86c75a before Venus
interlock; tests/test_joint_of.py and tests/test_joint_gate.py instead
extract actual final joint lease functions and passed. Host helper tests
use exact built R15 vmlinux .notes and separately supplied compiled cold
DTB reference (not published); ten mock cases passed. For running host
tests, copy original included r13_evidence_base.py beside host script
and supply separately validated reference DTB file named
r15-airbrush-reference.dtb. Reproduction uses real device-independent
build files, not user logs.
