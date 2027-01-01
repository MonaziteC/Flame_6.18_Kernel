# Flame Airbrush recovery candidate

Rewritten against aosp-mirror/kernel_msm 6ef255005ceaae118d35fba8585de7ba1d4d5efb
(sm8150-floral-{airbrush,pcie}.dtsi, airbrush-pmic-ctrl.c, airbrush-spi.c,
s2mpg01-core.c). Original Dots workspace and its tests remain unavailable.
The R12 source checkpoint is fd68611ab42a525a7a5deef5c59349847abbe190.
Keep this directory separate from R12 vendor and boot packaging.

## Scope and prerequisites

This is a linkable kernel component. No bus registration, init action, userspace
entry point or automatic DMA submission. No automatic power at boot. Include flame-ab.dtsi
after the board DTS for offline checks only. The disabled PCIe1 controller uses
PM8150L GPIO2 active-low and CLKREQ on TLMM103. WAKE is unconnected.
TLMM102 stays with the camera MAX77826. Verify bootloader pin state before use.

A future board owner must zero-initialize all structures, serialize operations,
validate board revision, supply voltages, PON/READY and reset, and provide
verified chip ID and shutdown delays in microseconds. Never learn the expected
ID from the same read. Supply regulator handles in sequence.h order. This
implements the full-on transition only. On failure inspect seq.rollback and
retry off until held is zero before releasing handles. The SPI function is
limited to single aligned FSM reads on a trusted bus and address.

Create the pool only for an initialized, reserved nonzero remote DRAM range.
Keep the pool and PCI device alive. The caller must validate endpoint topology,
DMA mask, IOMMU and fences. Map imports an AP DMA-BUF and reserves device space.
The descriptor walker clips the last SG segment to bytes. Quiesce DMA before
unmapping, destroy the pool after all users exit. Board integration,
PCIe link bring-up, MSI routing and hardware reset remain open.

## Reproduction

    cc -Wall -Wextra -Werror -fsanitize=address,undefined -no-pie test.c -o /tmp/ab-test
    ASAN_OPTIONS=detect_leaks=0 /tmp/ab-test
    make -C "$KERNEL" O="$OUT" ARCH=arm64 LLVM=1 M="$PWD" modules

45 transition paths including 36 repeated release failures and successful
retry passed. ARM64 external module linked against prepared ACK
6.18.39-4k-g3dd93d5f1d92-dirty. Verified twelve flame_ab functions with nm.
Compiled the combined Flame DTS and checked disabled status and PERST in DTB.
No device runs or R12 binary compatibility claims.

R12 offline replay passed SEE, FastRPC, CSID latch ledger (2000 pairs),
and Codec2 first AU (24 coded frames plus 22 legacy mock cases). Codec2 used
the fixture generator and common headers extracted from f25-codec2-mmap/0001.
The original complete vendor, final kernel package and device acceptance
evidence are still required to verify the reported R12 build.

## Channel zero

Based on drivers/mfd/abc-pcie.c and include/linux/mfd/abc-pcie-sfr.h at
the OEM revision above. Board owner must validate chip revision and BAR
windows, initialize DRAM and MSI, clear stale events, and hold the link
and power throughout. Supply the correct revision-specific DBI override
address and shared spinlock. Initialize completion, zero all other fields.
Use one sleepable owner and dedicated channel 0. Bind flame_ab_irq to both
direction vectors before begin. No binding or MMIO occurs on module load.

Use one fresh mapping per transfer. Pin charges locked memory, uses long
term pins, and dirties device-written pages on release. DMA-BUF fence
synchronization remains the caller's responsibility. Do not access the
buffer during transfer. Keep map, chunks, engine and PCI references stable
through wait. Use a verified hardware chunk limit. A timeout or abort
retains the mapping. Only after hardware reset/quiescence, clearing IRQ
status and synchronize_irq on both vectors may the owner call recover
and unmap. No autonomous reset or retry. No on-device acceptance yet.

    cc -Wall -Wextra -Werror -fsanitize=address,undefined -no-pie data_test.c -o /tmp/ab-data
    ASAN_OPTIONS=detect_leaks=0 /tmp/ab-data

296064 split cases passed plus bounds, wrong channel, abort, timeout and
late completion tests. These exercise shared arithmetic and state transitions.
Actual MMIO and page pinning have compile and link coverage only.

    cc -Wall -Wextra -Wno-unused-parameter -Werror -no-pie -fsanitize=address,undefined mmio_test.c -o /tmp/ab-mmio
    ASAN_OPTIONS=detect_leaks=0 /tmp/ab-mmio

The unchanged engine.inc body runs against fake registers in 14 host scenarios
(two directions, seven outcomes). Checks cover 64-bit SAR/DAR, length and
doorbell ordering, clearing only channel 0, override readback, simultaneous
abort and done, timeout, late IRQ, stuck status, link loss and second-chunk
abort. Mocked locks and completion do not model concurrent hardware timing.
