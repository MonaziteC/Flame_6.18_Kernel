# Flame F25 R9 diagnostic vendor: reproducible offline source

This is an assembly and verification tool for the **specific, previously
audited R9 diagnostic artifact**, not a hardware test, a boot image generator,
or a general vendor patcher. It never mounts a filesystem, connects to an
Android device, flashes a partition, changes SELinux policy, modifies physical
persist, or downloads inputs. No actual vendor images, compiled libraries,
firmware, delta files, calibration or user logs are included in this source.

R9 derives from the exact R7 vendor so the original R7 codec configuration is
restored byte-for-byte, without disabling hardware codecs or adding an
unproven Codec2 service. Only the following existing files are replaced:

| Existing path inside vendor ext4 | Explicit local input | Exact candidate SHA-256 |
|---|---|---|
| /lib64/hw/camera.msmnile.so | --hal (diagnostic build only) | f2b6f7dca9b45b0bf0ac0b51882dd4c8854e10db364876f8a4b749e7d8a4766d |
| /lib64/libcamera.so | --core | 78a3875103361d03bf6ae0d3d89846a609d350c7d658703f17b2148ce14392b0 |
| /lib64/libflame_mapper5.so | --mapper | 6564be5d84346feb7cb7b76638e34fb4969b98feb0645504810b430b68970659 |
| /lib64/libminigbm_gralloc.so | --minigbm | a1f6bcccddb85e908cd0b3cbe47ff00713a15af0678810091e8a7a3671fe611b |

The first input is a separately built, reviewed diagnostic HAL, not the
production HAL. It does not advertise Android RAW capability, save camera
frames, or claim start-of-exposure timing or GCam acceptance. All four
expected original file hashes, numeric inode IDs, sizes, modes, UIDs, GIDs,
flags and SELinux values are pinned in assemble.py. Changes to any input
rather than the exact reviewed artifact are intentionally rejected.

## Requirements and offline invocation

Use Python 3.11+ and e2fsprogs **1.47.2** (debugfs, e2fsck; mke2fs for tests)
on a local Linux host. Supply each legitimate local artifact explicitly.
Keep the unmodified raw R7 and R8 images and original R8 release delta
(the delta that transforms exact R7 into exact R8). Do not substitute an
Android sparse image, differently built library, or any release variant.
There is no network dependency and no hard-coded host input directory.
Directory names may differ between local installations.

Example, with generic paths to be replaced by the operator's own local inputs:

    python3 assemble.py \
      --r7 ./inputs/vendor-r7.img \
      --r8 ./inputs/vendor-r8.img \
      --r8-delta ./inputs/r7-to-r8.delta.bin \
      --hal ./inputs/camera.msmnile.diagnostic.so \
      --core ./inputs/libcamera.so \
      --mapper ./inputs/libflame_mapper5.so \
      --minigbm ./inputs/libminigbm_gralloc.so \
      --dest ./vendor_Flame_R23-F25-Camera-SSC-R9-DIAGNOSTIC.img \
      --out ./r9-offline-audit

Both output paths must be new; their parent directories must already exist.
The diagnostic target basename is fixed deliberately. A private output raw
is opened exclusively and only after exact source validation, with no
in-place input writes; alias, symlink, already-existing output and incorrect
SHA are rejected. Allow 941,215,744 bytes for the new raw plus at least
500 MiB of free headroom and at least 16 MiB on the audit output filesystem.
No second full raw image is required. Keep all inputs offline/unchanged.

A failure may leave a new incomplete diagnostic raw or an audit directory
with preliminary allocation/fsck output; **do not use it**. The tool never
overwrites or deletes an existing file to recover. Resolve the cause and
choose a fresh output location before retrying an offline build. Only
audit.json and payload-lock.json written after every gate passes qualify the
result as the exact audited offline artifact.

## Why the assembly is narrow

A previously proven R7-to-R8 delta is replayed against both exact supplied
baselines first. Input payloads are checked for byte size, SHA-256 and
little-endian AArch64 ELF. A clone of R7 is created; debugfs punch, bmap -a,
and set_inode_field size adjust allocation of those four **original** inodes
without removing or recreating their directory entries. The persisted
logical-to-physical data block mapping is read back and compared to every
other file and directory map; only the verified allocated blocks receive
the corresponding payload bytes. Full read-only e2fsck runs before and after
the data writes. All paths and dir entries, sizes/owners/modes/flags, inode
numbers, relevant times, full raw xattr byte values and unchanged file/dir
block maps (including root) are checked. No changed R7 delta block may
overlap an unchanged directory/file data block. Original codec XML SHA and
bytes must match R7.

The real original release's ext4 superblock last-write value was 1798732860.
The wrapper fixes e2fsprogs' offline write-time environment to this already
recorded numeric value so rebuilding does not depend on host wall clock.
This is **filesystem build metadata only**, not sensor, runtime, exposure,
or device-log time. The actual final full raw SHA and both delta hashes
remain hard gates; a toolchain variation which cannot reproduce the exact
frozen bytes is rejected rather than asserted equivalent.

Both deltas use sorted records: unsigned little-endian 32-bit **byte offset**,
then 4096 replacement bytes. Independent streaming replay requires every
changed record to match target bytes, every absent record to be exactly
unchanged, and the full reconstructed SHA-256 to match.

Expected release digests (metadata facts only, no binary content):

| Artifact | Bytes | SHA-256 |
|---|---:|---|
| R7 raw | 941215744 | be1d41f0f6f2a670fd80a9003e4611934d1d8ce1ed8ea72dd0ae9f6dc9669b53 |
| R8 raw | 941215744 | 22a7835cc9990e2847331b698c2ddf7f8ee7c6a85288d9fe32d178a12fceac24 |
| prior R7-to-R8 delta | 20500 | 93b88e40d1b621006f9f42d0627ecb164b40b11a7faa717d878ba605fe756695 |
| target R9 raw | 941215744 | f87912ca40bccb2f6b686c189f8ae05501c944bbe681c9233b17946755e27fe9 |
| R7-to-R9 delta (630 records) | 2583000 | a9ff607830de9624badd0a53e3e568b83d691e5bca58a8d79b1b941e1262865d |
| R8-to-R9 delta (634 records) | 2599400 | 6cc508aac0794d22e8e3fa44105d366d90b3a3857b16496c9d0f529a116ad1e5 |

## Tests and evidence boundaries

    PYTHONDONTWRITEBYTECODE=1 python3 test_delta.py

This uses only temporary synthetic files: malformed/duplicate/unaligned/
out-of-range/redundant/missing/truncated delta records and bad digests;
input path alias, symlink and hardlink rejection; output non-overwrite;
a small 16 MiB ext4 sparse-file fixture with in-place inode-preserving
allocation/extension/shrink, complete xattr comparison, unchanged adjacent
file(s), pinned numeric superblock write time and full read-only fsck.
Two separately allocated synthetic clones must finish byte-identical.
The ext4 test is explicitly skipped if the pinned tools are not installed.
These synthetic tests passed using e2fsprogs 1.47.2. The existing released raw
and both existing deltas were also independently streamed read-only against
the portable verifier. This portable source adaptation was not used to
generate another full-size vendor clone; the already-reviewed raw remains
unaltered. Exact final SHA is still enforced on any new build.

This is not real-device qualification of RAW, GCam, Venus, audio, or SSC.
Do not distribute local vendor images, deltas, proprietary blobs, build
inputs, user logs, personal data, or generated audit path inventories.
Publish only assemble.py, test_delta.py, this README, and their source hashes.
