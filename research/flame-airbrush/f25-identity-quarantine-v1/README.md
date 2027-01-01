# Flame Airbrush identity quarantine v1 (future-only research)

This source-only incremental patch is **not** part of the R13 active
Airbrush merged-r2 build. Current R13 is status-only: do not create a
physical identity lock, perform a sysfs write, toggle PON, mount debugfs,
enable the cold profile, PCIe host/PHY, output rails or bus mastering, or
test on a phone. Do not overwrite the existing recovery directory with
this patch while reproducing the frozen R13 package.

Base: [exact merged-r2 source commit](https://github.com/MonaziteC/Flame_6.18_Kernel/commit/b3b4023d69ceab79659ce34aaf8198cf59a18ef2)
`b3b4023d69ceab79659ce34aaf8198cf59a18ef2`, tree
`5f799d4a45c5f1a324193da59f7a5b9fe873cb83`;
merged-r2 combined source patch SHA-256
`af02f9e1624b287fc0fcc919a72a1f5e1284fb1b9185f39bfbfa92ba3a8ff3bb`.
Patch `0001-id-quarantine.patch` SHA
`ea4d17a700beb4db5e2cf7b8b9787ddb57aa7b84edd319f142e030ca638e46a1`
touches only three paths in the existing recovery source. Preserve
the original checkout separately.

## Failure handling

The checked PON start/stop guard claims ownership before asserting PON,
and only releases ownership after low drive, successful readback and
READY low. Before this increment, `ab_measure_id` returned the error but
lost the local owner flag, and `ab_identity` freed both GPIO descriptors
and the dummy I2C client even on uncertain rollback. This increment carries
the uncertainty back to the caller; on that path it intentionally retains
the claims, caches an unverified negative result, logs quarantine and
blocks another attempt. It also requests a module ref for an experimental
module compilation. The intended recovery driver is built-in; a module
ref does **not** prove all races with an already-progressing unload or
provider unbind. All safe pre-power or confirmed rollback outcomes release
precisely the acquired resources. No new power operation, retry/reset,
rail/clock enable, device enumeration, DMA or firmware action is added.

**Important qualification limit:** retaining GPIO/dummy references is a
logical quarantine in a stable provider context, not proven hardware
ownership across external provider removal. The current code has not
closed the active adapter/dummy/provider lifecycle and does not prove
PMIC electrical pin state. Provider unbind/adapter removal can invalidate
those assumptions. See PROVIDER-LIFETIME.md. Until that is resolved with
a separately reviewed future identity-only candidate, this patch's physical
write path must remain blocked. It is reasonable to inspect source and run
offline fixtures only.

## Reproduction (offline)

In a disposable copy of the pinned merged-r2 source:

```sh
sha256sum -c <bundle>/BASE-FILES-SHA256SUMS
git apply --check --whitespace=error <bundle>/0001-id-quarantine.patch
git apply --whitespace=error <bundle>/0001-id-quarantine.patch
sha256sum -c <bundle>/PATCHED-FILES-SHA256SUMS
cd research/flame-airbrush/f25-recovery
bash identity-test.sh
bash check-host.sh
```

The patched identity fixture extracts the exact production
`ab_measure_id`, `ab_identity` and shared PON helper with isolated fake
provider calls. It checks 17 identity paths, 17 PON owner/rollback paths,
22 caller claim cleanup/quarantine paths including adapter/claim failure
and second attempt refusal. ASan+UBSan (LSan disabled because of restricted
ptrace) passed. The complete prior host checks (45 rails, 39 initial
register operations, 296064 split cases, 18 MMIO BAR and 18 PERST scenarios,
native sync ownership) also passed.

The changed `flame_ab.c` translation unit (including patched identity
source) was separately compiled with the exact ACK 3dd93d5f1/F25 generated
Kbuild command, Clang19.1.7 and both (a) offline merged-r2 object fixture
config and (b) actual shipping-profile config retaining external GENI.
No shared build source/output was mutated: source filename, output and
dependency file were redirected into the disposable copy, leaving all
actual compiler flags/headers/config unchanged. Both builds compiled
without warning/error. The actual release-config object contained
`identify_store`, `pmic_result_show` and retained quarantine symbols.
These are **offline object compilations only**, not final kernel link,
boot, PMIC operation or peripheral success. Do not replace external GENI
with the fixture built-in GENI configuration in any normal release.
