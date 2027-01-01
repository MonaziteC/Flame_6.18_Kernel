# Flame Airbrush recovery candidate

Rewritten against aosp-mirror/kernel_msm 6ef255005ceaae118d35fba8585de7ba1d4d5efb
(sm8150-floral-{airbrush,pcie}.dtsi, airbrush-pmic-ctrl.c, airbrush-spi.c,
s2mpg01-core.c). Original Dots workspace and its tests remain unavailable.
The R12 source checkpoint is fd68611ab42a525a7a5deef5c59349847abbe190.
Keep this directory separate from R12 vendor and boot packaging.

## Scope and prerequisites

This is a linkable kernel component. No bus registration, init action, userspace
entry point or DMA submission. No automatic power at boot. Include flame-ab.dtsi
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
Future descriptors must clip the last SG segment to bytes. Quiesce DMA before
unmapping, destroy the pool after all users exit. AP user pointer pinning,
PCIe link bring-up, IRQ, DMA completion and recovery remain open.

## Reproduction

    cc -Wall -Wextra -Werror -fsanitize=address,undefined -no-pie test.c -o /tmp/ab-test
    ASAN_OPTIONS=detect_leaks=0 /tmp/ab-test
    make -C "$KERNEL" O="$OUT" ARCH=arm64 LLVM=1 M="$PWD" modules

45 transition paths including 36 repeated release failures and successful
retry passed. ARM64 external module linked against prepared ACK
6.18.39-4k-g3dd93d5f1d92-dirty. Verified six flame_ab functions with nm.
Compiled the combined Flame DTS and checked disabled status and PERST in DTB.
No device runs or R12 binary compatibility claims.

R12 offline replay passed SEE, FastRPC, CSID latch ledger (2000 pairs),
and Codec2 first AU (24 coded frames plus 22 legacy mock cases). Codec2 used
the fixture generator and common headers extracted from f25-codec2-mmap/0001.
The original complete vendor, final kernel package and device acceptance
evidence are still required to verify the reported R12 build.
