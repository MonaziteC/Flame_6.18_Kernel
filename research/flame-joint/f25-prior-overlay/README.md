# Historical F25 → R12 kernel source reconstruction

The public repository's pinned five F25 patches are the starting point on ACK
3dd93d5f1d922d5aa97103f2322c46b724c62e17. Historical overlay sources come
from bdcf68cd32c02c84356c6b2c170e9cdbec7f9c90. Do not use a different
release or blindly reapply patches to an already modified tree.

`source-lock.json` records individually hashed old inputs, 22 ordered patch
inputs and 5 output checkpoints for all touched files. The old R11 native
kernel binary and each old external module are separate artifacts; this
reconstruction does not grant binary identity. R12 trace-review CAMSS is an
alternative, **not** an additional patch after the historically locked
645a901a physical frame sync patch. R10's encoder-observation patch was not
installed. The original Venus C2 opt-in source is part of the reconstruction,
matches the R11 lifecycle patch lines exactly, and remains off by default.
No new driver activation is performed.

```sh
python3 replay_overlay.py /private/exact-f25-source /source/Flame_6.18_Kernel /private/new-overlay
```

The first input must contain the full 43 required files in their original
F25-patched state (for files untouched by F25, exact ACK bytes). Script
validates everything before editing, creates a fresh isolated subtree only,
runs each patch dry-run then apply with fuzz=0, verifies 5 checkpoints, and
publishes 47 touched files if all agree. It does not build, mutate the input
tree or mix old kernel/module binaries. Apply the checked files to an
independent complete ACK workspace and use the exact R11 extracted config,
normal full Kbuild and real module-Symbol CRC matching for release integration.
All unrelated kernel files must retain proven source; the 22 overlays contain
the established R2 USB and audio limits, not replacements for them.

```sh
python3 compose_direct.py /source/Flame_6.18_Kernel r13 /private/actual-raw.dtb /private/new-direct.dtb --dtc /toolchain/dtc --fdtoverlay /toolchain/fdtoverlay
```

For R7, R12, or the specific reviewed R13 raw DTB, the latter tool pins both
raw and output digest, uses original strict semantic layout checks and source
generator (no dynamic device actions), and verifies the direct-disabled
Venus DT and all other node bytes. The three accepted bases are explicit
historical/current pins, not authority to apply to any new kernel.
Do not substitute a raw DTB for a direct candidate or use the previous R11
direct image as a final R12/R13 image, since that discards SEE and Airbrush
DT work. The original tool's DT overlay is compiled without `-@` to avoid
a new unintended __symbols__ node; the expected offline overlay-specific
warnings are not actual DT verification failures.

## Independent validation in this reconstruction

- All 22 dry-runs and actual applications passed. Repeated source replay
  reproduced all 47 files. R9 CAMSS original and edited source pins, initial
  Raphael 18 changed-file checksums, R10 HFI message source, R10/R11 five
  QRTR/GLINK files before/after, exact R12 FastRPC 1101cbcf… and canonical
  R12 SEE patch matched historical pins. R11 lifecycle vdec hunks align
  exactly after the original 22-line C2 opt-in source patch. Full historical
  R11 source digest was not available, so no byte-identical full-kernel
  conclusion.
- Real extracted-code host fixtures passed: R11 QRTR/GLINK bounded data,
  R11 Venus session lifetime, R12 SDSP next2 freezer (20,516 lanes), R12
  SEE sleepstate (100 prepare/post pairs and 9 lifetime checks), R12 CAMSS
  SOF (2000 pairs and negatives). ASan/UBSan enabled; sandbox lacks LSAN
  support. These are not physical phone results.
- Actual compilation of R7 pre-Venus DTB reproduced historical 7aa5cee…,
  and direct disabled DTB 385d97e7… reproduced the original R11 shipped
  DTB byte-for-byte. R12 raw SEE DTB a83215d7… reproduced its prior
  review hash; its merged direct DTB 35bb8421… differs from old R11 direct
  only by SEE's opt-in property and new sleepstate-see child. Other property
  bytes are identical, including USB, audio, clocks and SMMU.
- The reviewed R13 raw 41413a1e… + direct Venus composition SHA 1a199c2b…
  preserves all 1031 original R13 nodes byte-identically except three
  necessary previously unassigned phandles, adds precisely 11 Venus nodes,
  and passes SID/IOVA checks. Relative to R12 direct, physical phandle changes
  resolve to the same nodes. The only other changes are the disabled Airbrush
  profile, its documented pinctrl/supply references, and PCIe1 corrected
  endpoint mapping 0x1e7e; no other nodes are removed. PCIe1, PHY1, Venus and
  profile remain disabled by default.

No source, data or binary is acquired from a live phone by these scripts.
No proprietary input files or built ELF/DTB included. User-device runtime,
full kernel and module ABI, and Android functionality are separate gates.
