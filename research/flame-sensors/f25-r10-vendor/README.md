# Flame F25 R10 joint sensor-recovery vendor: reproducible offline source

This is the assembly and read-only verifier for the exact, reviewed R10
**joint diagnostic** vendor artifact. It never mounts a filesystem, accesses
an Android device, flashes a partition, writes physical persist, changes the
Android system image, mutates R9, or downloads inputs. No vendor image,
proprietary libraries, actual generated deltas, user logs, calibration or
runtime records are included in this source-only package. Use only authorized
local inputs. Architectural choices and actual device qualification are
separate from offline assembly/replay.

R10 starts from the immutable R9 diagnostic raw and replaces precisely twelve
**existing regular-file inodes**. It includes the targeted A5 ASH watchdog
race repair (preserves genuine timeout behavior), the exact A2 reviewed
listener/gate/init changes and latest generation checks, the A3 reviewed real
sensor catalog/seed changes, and the additive combined A2/A3 policy/context
fragments. No vendor image path is added or removed. The R9 four camera
libraries, original R7 codec XML and already-built native DSP private DSO
are protected exact hashes; all other file contents/metadata are also checked.
RAW capability is still off. No unproven Codec2 or sensor provider is added.

## Exact reviewed payloads

The `manifest.json` source-stage lock specifies sizes and complete candidate
SHA-256 for all twelve payloads. `assemble.py` pins the original R9 bytes,
inode, mode, UID/GID, flags and SELinux label for every target. Targets:

- `/lib64/libash.so` (A5 narrowly repaired watchdog)
- `/lib64/sensors.ssc.so` (A3 scoped real catalog path)
- `/bin/flame_sensor_seed`, `/etc/init/flame-sensor-seed.rc`
- `/bin/flame_sscrpcd`, `/bin/flame_ssc_gate` (final revised gate)
- `/etc/init/android.hardware.sensors@2.0-service-multihal.rc`
- `/etc/init/init.flame618.rc`, `/etc/init/vendor.sensors.sscrpcd.rc`
- `/etc/selinux/vendor_property_contexts`, `/etc/selinux/vendor_file_contexts`,
  `/etc/selinux/vendor_sepolicy.cil` (combined reviewed append-only fragments)

A2 and A3's actual combined CIL strict differential had exactly the same
historical 14 assertions/19 pairs as the original baseline (no new failures).
Structural scratch compile and 100 effective access-vector checks passed;
seven real merged file-context label lookups passed. This does not alter the
existing Enforcing strategy. The assembler does not bypass any policy review.
It accepts only the exact previously reviewed binary/text payload hashes.

## Artifact locks

| Artifact | Bytes | SHA-256 |
|---|---:|---|
| Exact base R9 raw | 941215744 | f87912ca40bccb2f6b686c189f8ae05501c944bbe681c9233b17946755e27fe9 |
| Exact target R10 raw | 941215744 | 7eba7198b0a3dc5a881942973bba11bfc629b4951b2e2385728ede658720bcb4 |
| R9→R10 delta (49 records) | 200900 | 8a25e2ee4e43d9b98fcb184865e6c7e141b55568e605cb221317423b6e96bbd4 |
| R10→R9 inverse delta (49 records) | 200900 | 83970d4c98c68d1fb93f6f0c91f162c938f3d95cd53ddcd4aa75abfac5f05b36 |
| Final manifest | 2630 | beb528c1ae2e4abc3137e75dabbcb8309b1ae2adb120fc679a82f290b48d08a5 |

Delta encoding: sorted records, 32-bit little-endian **byte offset**, followed
by exactly 4096 replacement bytes. Strict independent streaming replay checks
all changed and unchanged blocks, source and reconstructed target SHA, ordering,
range, and exact set. The inverse restores the exact R9 raw. An Android sparse
image or different base is rejected. Neither file is a native sparse-image
format or a full raw image.

## Requirements and offline invocation

Python 3.11+ and exact e2fsprogs **1.47.2** debugfs/e2fsck (mke2fs only for
synthetic tests). Set PATH/LD_LIBRARY_PATH as appropriate to your installed
matching tools. Use the actual previously reviewed agent source/build artifacts
not intermediate objects or vendor binaries from another device. All host paths
are explicitly supplied by the operator; no hardcoded source directories.

Reproduce the manifest and twelve small local payloads from the exact local
build outputs and original R9 bytes (no raw creation):

    python3 prepare_payloads.py \
      --base ./inputs/vendor-r9.img \
      --ash ./inputs/libash-candidate.so \
      --a2work ./reviewed-a2/work --a2 ./reviewed-a2 \
      --a3 ./reviewed-a3/catalog --out ./private-r10-inputs

`--a2work` is the reviewed A2 gate/listener/rc output directory; `--a2` is its
reviewed CIL and property context fragment directory. `--a3` contains the A3
`candidate/` outputs and exact reviewed catalog CIL/file-context fragments.
The script checks all source file hashes and merges only the exact original
R9 prefix plus reviewed fragments in their pinned order. It generates the
byte-identical final manifest hash before creating any output. A fresh
output directory is required. Keep the resulting local payload files private.

Read-only plan (no clone/delta/audit output):

    python3 assemble.py --base ./inputs/vendor-r9.img \
      --manifest ./private-r10-inputs/manifest.json \
      --inputs ./private-r10-inputs/payloads --plan

Authorized offline assembly (one new raw file only):

    python3 assemble.py --build --base ./inputs/vendor-r9.img \
      --manifest ./private-r10-inputs/manifest.json \
      --inputs ./private-r10-inputs/payloads \
      --dest ./vendor_Flame_R23-F25-Camera-SSC-R10-RECOVERY-DIAGNOSTIC.img \
      --out ./r10-audit --reserve-mib 96

The exact raw, audit output paths and all required parents must be distinct;
existing outputs, symlink inputs/outputs, path aliases, hardlink aliases,
unknown targets, incorrect manifests, wrong payloads and nonmatching input
SHA are rejected. Source R9 is opened read-only and checked again at the end.
The actual R9 had just 694 all-zero blocks and 229,095 nonzero blocks, so even
exact sparse copying requires approximately 895 MiB physical allocation:
never assume unused ext4 blocks are zero or save space by dropping them. The
builder checks capacity for that exact clone plus requested headroom (at least
64 MiB; default 96 MiB) and small audit/delta output. It skips only byte-zero
blocks, verifies the exact copied source SHA, and never creates a second
full raw. Only the designated new output file receives debugfs/raw writes.

Read-only independent replay and actual frozen target verification:

    python3 assemble.py --verify-existing --base ./inputs/vendor-r9.img \
      --manifest ./private-r10-inputs/manifest.json \
      --inputs ./private-r10-inputs/payloads \
      --dest ./vendor_Flame_R23-F25-Camera-SSC-R10-RECOVERY-DIAGNOSTIC.img \
      --out ./r10-audit

A failure during build may leave incomplete newly-created files. Do not use
them; the script does not overwrite or delete existing files to recover.
Only an exact frozen SHA, completed full audit and both delta replays qualify.

## Actual offline assembly and proof scope

With the exact R9 raw, full path traversal checked 3,293 paths, 366 directories,
3,300 raw xattr values and 3,005 file/directory data mappings. The actual
assembly used debugfs to adjust allocation of the twelve original inodes and
read back the persisted logical/physical blocks, then wrote payload bytes
only to those validated, non-overlapping allocated blocks. Full read-only
`e2fsck -f -n` passed before mutation of payload data and afterward. All paths,
numeric inode numbers, ownership, mode, labels, raw EA bytes, flags, relevant
metadata and all unchanged file/directory mappings were intact. No delta
block overlapped any unchanged file/directory data block. Both forward and
inverse deltas independently reconstructed the exact frozen target/base SHA.

The offline filesystem write-time used in the actual build is the frozen
1798735888 seconds (e2fsprogs environment). It is **offline build metadata
only** and is deliberately reproducible; it is not any device, sensor,
exposure or runtime timestamp. Library target and delta hashes are hard
frozen now so future mismatched rebuilds fail.

`python3 test_assembly.py` runs synthetic-only sparse-copy, negative path and
manifest, malformed delta, grow/shrink/same-size existing ext4 inode,
full raw-EA and unchanged data-map, deterministic filesystem time, two
byte-identical small cloned outputs and bidirectional replay fixtures. With
matching e2fsprogs 1.47.2 all three test cases pass. Actual frozen raw and
both delta files are additionally available for independent read-only
verification by the authorized holder (not distributed in source).

The R10 changes require combined physical qualification. No absence of reboot,
sensor registration, offline code success, replayed SHA, or diagnostic property
by itself proves sensors, automatic brightness, native Venus frame, GCam,
RAW, or audio functionality. User/device validation is separate.
