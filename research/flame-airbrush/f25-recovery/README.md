# Flame Airbrush recovery candidate

Rewritten against aosp-mirror/kernel_msm 6ef255005ceaae118d35fba8585de7ba1d4d5efb
(sm8150-floral-{airbrush,pcie}.dtsi, airbrush-pmic-ctrl.c, airbrush-spi.c,
s2mpg01-core.c). Original Dots workspace and its tests remain unavailable.
The R12 source checkpoint is fd68611ab42a525a7a5deef5c59349847abbe190.
Keep this directory separate from R12 vendor and boot packaging.

## Scope and prerequisites

This offline B0 normal-ROM experiment includes a PCI endpoint driver and
a separate ACK QCOM host patch. No automatic DMA or
boot-time power. The PCIe1 controller, PHY and cold profile remain disabled.
The profile deliberately has no expected PMIC revision. An enabled controller
without an enabled, independently identified profile fails before PON.
TLMM102 stays with camera MAX77826. PERST is PM8150L GPIO2 active-low.
The unused generic TLMM104 enable property is removed.

## Cold enumeration design

The board-specific host path owns I2C18 address 0x66 exclusively. Never
combine it with another S2MPG01 driver. It uses the OEM staging driver
register sequence, keeping PERST asserted until rails and LN_BB_CLK2 are up.
PON is TLMM29, PMIC READY is PM8150L GPIO11, FW PATCH GPIO1 stays low.
The OEM normal profile allows zero SMPS2/LDO5/S60 delays and requires
8000 us after LDO4. The legacy regulator helper is a separate alternative
and is not called by this host path. The host checks PWRGOOD after PERST
release. Endpoint probe waits for PM8150L GPIO10 and verifies PCI identity,
direct 0001:01:00.0 topology, DMA IOMMU domain and BAR0 length. It reserves
32 MSI vectors and requests channel zero indices 15 and 23 with pci_irq_vector.
Single BAR0 offsets follow abc-pcie.h and abc-pcie-sfr.h (ML3_DEV).
The endpoint registers before the host for a built-in build. Missing or
unbound endpoints trigger host teardown. Keep bus mastering off until DDR
training, reserved memory and client ownership are established.

This is not production power management. The opt-in host rejects suspend
to keep sleeping I2C out of noirq. PMIC fault interrupts, shutdown across
reset, retention, DDR training, firmware/client paths, chip revision and
hardware timing are unverified. Do not enable on a phone. No alternate OTP
boot. If a rail cannot be released, rollback stops to preserve dependencies
and the host logs the failure. No claim of safe physical shutdown on I2C loss.

## Offline checks

    bash check-host.sh
    bash build-check.sh "$KERNEL" "$OUT/.config" /fresh/abc-check

Use ACK 3dd93d5f1 with the Flame board DTS, Clang 19, kernel host tools,
dtc/fdtget and a new scratch path outside the source. The helper stages a
shadow tree, enables GENI I2C in its own config, builds the three ARM64
objects and Flame DTB, performs a relocatable link and checks DT wiring.
No final vmlinux, boot image or device test. The prepared local config lacked
GENI I2C. Check other GENI buses for duplicate external drivers on integration.
The PMIC fake injects failures into all 39 initial register operations,
including writes that reached hardware before error, and checks rollback.
The DT gate rejected a synthetic TLMM102 PERST collision.

The kernel-only preparation API accepts the native synchronous USER/remote-FD
subset of the OEM descriptor (`_IOW('U', 2, ...)`, 64 bytes on LP64). The
remote byte range is resolved from the caller's actual allocation and offset;
it is not allocated afresh for each transfer. Only DMA-BUFs exported by this
particular DRAM pool are accepted. A buffer pins its pool and device until
its last reference is dropped. Direct physical addresses, foreign handles,
AP DMA-BUF imports and nonzero local offsets are not supported. This is not
a registered noronha, DRAM, TPU or state-manager character device.

The board owner must train DRAM, validate and exclusively reserve the bank,
scrub residual contents before sharing between clients, hold a physical power
and link lease and prove operational bus mastering. No such owner is enabled.
The driver exposes no allocation or DMA ioctl and leaves PCI bus mastering
off. A missing transfer lease rejects a submission before MMIO.

## Reproduction

    cc -Wall -Wextra -Werror -fsanitize=address,undefined -no-pie test.c -o /tmp/ab-test
    ASAN_OPTIONS=detect_leaks=0 /tmp/ab-test
    make -C "$KERNEL" O="$OUT" ARCH=arm64 LLVM=1 M="$PWD" modules

45 transition paths including 36 repeated release failures and successful
retry passed. ARM64 external module linked against prepared ACK
6.18.39-4k-g3dd93d5f1d92-dirty. That earlier snapshot verified twelve flame_ab functions with nm; it predates the native descriptor changes below.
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

Use one map per transfer and serialize prepare/submit/wait/unmap. The AP
long-term pin charges locked memory and dirties device-written pages on
release. The engine checks the non-sleeping lease and matching PCI device,
reserves the channel before building descriptors, and accepts only the
matching Linux read/write IRQ. Lock, map, chunks and device lifetime must
last until confirmed completion. Aborts and timeouts quarantine the map;
there is deliberately no boolean override or recovery API until board reset,
IRQ synchronization and real hardware quiescence can be proved. This is
not ready for online DMA, reset, hot-unbind, suspend or production use.

    cc -Wall -Wextra -Werror -fsanitize=address,undefined -no-pie data_test.c -o /tmp/ab-data
    ASAN_OPTIONS=detect_leaks=0 /tmp/ab-data

296064 split cases passed plus bounds, wrong channel, abort, timeout and
late completion tests. These exercise shared arithmetic and state transitions.
Actual MMIO and page pinning have compile and link coverage only.

    cc -Wall -Wextra -Wno-unused-parameter -Werror -no-pie -fsanitize=address,undefined mmio_test.c -o /tmp/ab-mmio
    ASAN_OPTIONS=detect_leaks=0 /tmp/ab-mmio

The unchanged engine.inc body runs against fake registers in 18 host scenarios
(two directions, nine outcomes). Checks cover 64-bit SAR/DAR, length and
doorbell ordering, clearing only channel 0, override readback, simultaneous
abort and done, timeout, late IRQ, stuck status, link loss and second-chunk
abort, rejected masking/enable writes, wrong-vector IRQ, foreign endpoint
and missing power lease. Mocked locks do not model hardware timing.

`sync_test.c` compiles the actual remote allocation, descriptor preparation
and release paths using fake DMA-BUF/VM/kernel backend calls. It checks the
LP64 ioctl layout, FD/pool ownership, address bounds and lifetime when an FD
and the original pool reference close before the transfer map. No hardware
transaction, proprietary library invocation or DDR access is implied.

## Manual identification source

The built-in experiment adds an explicit privileged driver attribute for
a single PMIC observation per driver lifetime. The host must be disabled,
the board and DT flag must match, and the I2C address and GPIOs must be
available. Both READY and PON must initially read low. The operation asserts
PON, waits for READY, reads register zero twice, then attempts PON low and
verifies READY low. It can fail to turn off on a hardware fault. No automatic
PMIC ID acceptance, output rail enable, PCI enumeration, or DMA is triggered.
Check-Flame reads only the cached result. No SELinux grants are included.
Run identity-test.sh for the identity and PON lifecycle fault-injection tests.

### Reconciliation against Floral board wiring

The F25 base inherits the generic ACK PCIe requester map (requests from
01:00.0 use SID 0x1e01). The Google SM8150 kernel at `6ef255005ceaae118d35fba8585de7ba1d4d5efb`,
`arch/arm64/boot/dts/qcom/sm8150-pcie.dtsi`, explicitly gives 01:00.0
SID 0x1e7e. This disabled profile sets that specific SID and preserves
0x1e00 for the root complex. The compiled-board gate checks both and rejects
a RID mask that aliases 01:00.0 to the root BDF, in addition to checking
the camera and reset pin owners. Run `bash check-dtb-negative.sh <F25-DTB>`
to test mutations on temporary copies. This is a static wiring check, not
evidence of on-device SMMU translation or PCIe link training.

Both the manual ID reader and the cold host refuse an already-high PON or
READY line. They assume cleanup responsibility *before* the first output
drive, since an error can arrive after the pin changes. On exit they drive
PON low and check both PON and READY. Cold shutdown now reports an
unconfirmed PWRGOOD deassertion before continuing the existing reset-first
fallback. A failed shutdown is still an unknown physical state, not a safe
retry. No local test powers a phone.

The opt-in cold path, unlike generic QCOM, fails before switching rails if
the active-low PERST descriptor is missing, not unique or cannot be driven.
A release failure cannot advance to PWRGOOD; drive errors and mismatched
GPIO readback are reported. A GPIO controller can return its cached output
state, so these checks do not prove the pad voltage or the PCIe link.
