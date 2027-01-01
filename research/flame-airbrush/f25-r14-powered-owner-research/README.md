# Future built-in S2MPG01 owner readback. NOT a runnable R13/R14 feature.

This is source for review, not an Android control, not a partly enabled probe,
and not a replacement for normal camera/PMIC/PCI bring-up. No sysfs node,
initcall, module, PMIC power transition, reset, scan, PCI bus enumeration or
IOMMU/accelerator access. Do not add a wrapper to the old PCI global identify
attribute. Do not write to a live board on the basis of this source.

## What was established

* The original Pixel 4 Floral board DT declares a real S2MPG01 client at
  QUPv3 SE18 / I²C 0x66. The original S2MPG01 MFD read function uses its
  chip ID register (0x00). Its print-id accepts the actual 8-bit revision;
  it does not prove any particular constant. Different from a PCI endpoint
  reporting Google 1ae0:abcd.
* Qualcomm GENI takes its adapter offline via i2c_del_adapter before freeing
  its transport. The ACK core removes a client driver's dev_groups before
  calling that driver's remove and freeing its managed objects. This favours
  a read in the existing owner's context, not a borrowed dummy client.
* The physical PMIC GPIO11 is GPIO chip **offset 10**, active-high (PM8150L
  physical numbers start at 1). OEM config is normal function, **digital
  input**, VIN1 (1.8 V), bias disabled. TLMM29 is PON, **not TLMM102**
  (camera). Qualcomm TLMM gpiod_get value returns the sampled input bit,
  unlike debugfs's output latch representation. The PMIC GPIO debugfs output
  is partly cached and is not this proof.
* An R13 hardware identity control can be registered in the PCI driver even
  if the endpoint, owning PMIC client, or its electrical config is absent.
  R13 can emit wrong-driver from a non-existent class-style adapter link.

Sources: Google Floral downstream tree at 6ef255005ceaae118d35fba8585de7ba1d4d5efb,
sm8150-floral-airbrush.dtsi, s2mpg01-core.[ch]. ACK/F25 baseline:
i2c-qcom-geni.c (and the built external source), i2c-core-base.c,
i2c-core-smbus.c, pinctrl-msm.c, pinctrl-spmi-gpio.c, drivers/base/dd.c.

## What this narrow reader does

The caller must be a **real, active S2MPG01 owner** with an independent secure
lifetime/power reference, its own mutex serializing power-down/reset/other
users, and its own already-claimed PON and READY descriptors. These arguments
are trusted internal types, not data from userspace. This contract is NOT
satisfied by the disabled R13 profile or by a fabricated dummy driver.
Managed dependencies from the owning client to the exact GPIO suppliers
must be established at probe and unbind/PM races tested before wiring it.
There is no caller now. Static per-kernel once is not reset by owner rebind.

The real wrapper verifies firmware paths by canonical OF node pointer, exact
platform provider and hardware line identity, GENI driver association and an
already-powered/active bus; it takes try-only device/owner/bus locks.
It requires GENI adapter retries zero. Named non-destructive GPIO block status
registers are read bypassing the PMIC regmap cache. For reviewed LV/MV subtypes
with VIN1 support: before, between and after the two fixed chip-ID reads,
check the actual configured electrical mode, no DTEST, master enable, READY
level and actual PON high. Unsupported subtypes/modes refuse; don't whitelist
a new one without its binding or register documentation. The first protocol
attempt consumes the boot's sole slot even if it fails. No ID is published
unless both return and agree and all power/READY gates still hold. Output
0x00 or 0xff is an observed byte, never a fabricated identity match.

On success the only conclusion is 'S2MPG01 ID register read back twice,
same byte, while supply stable'. This does not prove Neural Core, PCI,
firmware, DDR, accelerator DMA, face unlock or HDR+. GENI itself may use
its normal I²C controller transport; this is not an accelerator DMA test.

## Release gates still open

1. Use the host evidence output to distinguish exact GENI parent, address
   occupancy, two GPIO provider observations, and reference DT differences.
   Inspect only relevant public reference paths. A registered client may
   still be unbound. Never accept a new runtime SHA blindly. Current R13 has
   not established an already-powered qualified 0x66 owner.
2. Preserve existing vendor/GPIO ownership and separately qualify the real
   owner: (de)probe/child & supplier lifetime, PM notifier and system sleep,
   pinctrl states, exact mutex that serializes PON changes as well as direct
   regulator callers, suspend/parent removal and adapter unbind. Under CPU
   stress, inject contention and removal in the actual kernel with lockdep.
   References plus trylocks do not prove the whole parent/removal graph.
3. This source **does not awaken** a cold target. For a cold-only board design
   a mutually exclusive dedicated GPIO+I²C owner with reviewed rollback and
   provider teardown through any error, or wait for a qualified real owner
   to power it normally. No duplicate client or automatic PON simply to make
   a diagnostic return. Do not use the PCI host's R13 global write interface.
4. The algorithm has a finite operation count and no driver retry loop; GENI
   includes its own command/abort timeouts, and no hard wall-clock guarantee
   has been shown against a stuck kernel/PMIC bus. Controller/GPIO lifecycle
   concurrency is not fixture-verified; no real user-device test was done.
5. Do not expose this across system suspend or dynamically remove it; do not
   present software checks as physical verification. Legacy quarantining alone
   doesn't guarantee safe low on an uncertain power-off.

For object checking only, use the release ACK cross-toolchain/config:
make -C OUT M="$PWD" ARCH=arm64 LLVM=1 owner-read.o
Host tests: cc -std=c11 -Wall -Wextra -Werror test-sequence.c -o /tmp/ab-test &&
/tmp/ab-test. Tests exercise software logic, not hardware or kernel concurrency.
