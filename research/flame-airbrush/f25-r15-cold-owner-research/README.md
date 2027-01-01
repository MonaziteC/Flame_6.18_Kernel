# R15 Airbrush cold PMIC ID – isolated research, NOT release

R14 phone confirmed exact GENI controller and two GPIO providers, no
visible 0x66 client and no PCI identity. A powered-owner read cannot work
in this actual cold configuration. Only S2MPG01 PMIC revision targeted,
not ASIC, PCIe, accelerator DDR/DMA, firmware, HDR+, Face Unlock or Neural
Core. The separate static DT I2C client at SE18/s2mpg01-id@66 owns the
address. No automatic GPIO or PON during probe/boot.

## Electrical and source contract
Google Floral sm8150-floral-airbrush.dtsi and s2mpg01-core.[ch] at
6ef255005ceaae118d35fba8585de7ba1d4d5efb: SE18 address 0x66, CHIP_ID
register 0x00, PON TLMM29 GPIO drive 2mA no bias, READY PM8150L GPIO11 normal
digital input VIN1 (1.8 V), no bias; one 2 ms rise settle and 15 ms ready
window. Original reset GPIO2 active-low/pull-down from
sm8150-floral-pcie.dtsi. GPIO102 belongs to camera and is never touched.

The exact Qualcomm TLMM provider reads native mux/OE/pad/latch/drive/bias
with its internal lock; the actual SPMI provider regmap bypass-reads ONLY
non-read-clear known configuration/status registers of GPIO11 and GPIO2.
Unknown configurations, unsupported subtypes, non-CMOS or zero-drive
reset, VIN encoding out of range, missing cold low proof => no PON. OEM
PERST did not specify a VIN or drive; the observed valid CMOS encoding,
low latch and status do not prove measured physical low voltage. No
unreviewed pinctrl changes or raw register writes. PON may energize
PMIC power-on defaults: not a claim on unmeasured internal rails. GPIO
ASIS claim can synchronize latch; check before, immediately after, and
finally, quarantine any loss of cold proof. Keep GPIO ownership with
uncertain power, no second power cycle.

## Exact variant, lifetimes and preserved baseline
* Experimental default-off CONFIG_FLAME_ABC_COLD_ID, preserve original
  OF_DYNAMIC=y (Venus needs of_changeset), OF_OVERLAY=n, I2C_CHARDEV=n,
  I2C_SLAVE=n, GPIO_SYSFS=n, no forced module unload and existing built-in
  provider config. Keep GENI external: rebuild the exact early external
  module with the scoped SE18 PIO patch; full KMI/re-sign/load-order proof
  pending. Never change generic controller behavior.
* DT transform exactly removes old global identity marker from disabled
  PCI host and adds only SE18 PIO property + dedicated client with actual
  PON/READY/PERST phandles. Host/PHY/profile stay disabled. Reference input
  byte pin 1a199c2b36a3fea4af358d6ab7a462d26e3fd1b2e87a8141ff32f607899cff66;
  output compiled DTB 88186790e9478560bec8645972bea51de2b3b7a6e6ef46a6425c5c522040dcdd.
  Exact structure/property equality for all other nodes. R14 live DT had
  ONE extra property at common node; identify its public field name and
  review bootloader origin/effect before any new runtime lock. No relaxation.
* GENI opt-in checks exact target, existing valid I2C firmware and FIFO.
  Does not automatically load firmware for invalid protocol. Disables
  DMA for this SE only; exact patched driver advertises internal token.
  Old external module cannot satisfy owner. One-byte SMBus transfer uses
  native FIFO, not GPI/DMA or any accelerator resources.
* Separate preflight sysfs attribute checks actual electrical config and
  supplier identities without GPIO ownership or bus transactions. Real
  identification demands explicit authorized one-shot, one boot. Two
  fixed reads agree and READY/cold-down proof succeeds before publishing
  byte. No arbitrary PMIC input/output commands, no PCI, no ID retry.
  Native controller abort waits bounded in normal cases; no hard wall
  clock guarantee for hung kernel/PMIC/GENI.
* Managed dependency links to exact GPIO/SPMI suppliers. Try-locks on
  controller, providers, owner and system transition, real SRCU managed
  transitive supplier graph with depth 16/count 128 cap. Exact known
  OF provider graph incl GCC, GPI, SMMU, RSC, clocks, IRQ and CPU-domain
  ancestors; unknown/detaching provider fails closed before operation.
  Temporary module ref for existing GENI (only module provider).
  Manual unbind restricted only that explicit OF relationship while active
  or quarantined, not broad GENI ban. Separate boot freezes exact OF nodes
  and listed provider subtrees before direct OF property/attach/detach
  and entire changeset apply/revert; /soc@0 exact, not whole subtree;
  Venus own dynamic nodes unaffected by matcher. No post-mutation notifier
  veto. Scope is trusted pinned kernel, not adversarial privileged code or
  arbitrary out-of-tree mutations.
* Normal shutdown notifier marks stopping before device_shutdown, waits
  for finite active lease; PM suspend blocked during active/unknown power.
  Panic/emergency reset, external power loss and physical failure not
  qualified. Quarantine retains legitimately acquired pins and GENI module
  reference only; no retained adapter ref or device mutex after active ops.

## Validation and remaining gates
17 local transaction cases (failure at every action, mismatched reads,
unknown/failed low). Seven actual ARM64 objects compiled against cached
F25/R13 ACK Kbuild/Clang config plus candidate macro; exact source preimage
hashes, source patch, output object receipts. Never changed original R13
source, built/linked bootable kernel, signed module or user device. No full
config replay, ABI/modversions, full kernel link, real provider/OF stress,
runtime lockdep, physical measurement or true chip read. The independent
OF matcher review confirms disjoint Venus and candidate paths.

Must review exact combined linked image and candidate DT fingerprint;
KMI/re-signed external module, actual managed supplier tree, teardown/
suspend/ordinary reboot lock ordering, provider errors and physical pad
state on independent experiment boot. Existing R13 ambient behavior stays
untouched. If cold preflight cannot establish stock configuration, stop.
Next step is exact provider-owned, physically qualified pinctrl transition,
not weakening gates. No test command or boot/reflash instructions
distributed in this research source. Do not deliver as usable detection.

build_variant.py generates patch and isolated changed objects from
independently pinned ACK and exact prior external GENI .cmd recipe.
build_cold_dtb.py validates original reference DTB and produces exact
approved development variant. Source-only archive excludes all binaries,
device logs and remote artifacts. Original reference DTB supplied
independently.
