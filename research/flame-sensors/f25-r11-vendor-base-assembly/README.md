# Flame F25 R11 stability/diagnostic vendor assembly

**Verified offline, not device accepted.** This exact assembly adds only reviewed R11 sensor stability/diagnosis to immutable R10. It does not claim the R10 true watchdog cause has been demonstrated, does not eliminate the true watchdog, and cannot promise wake/recovery on hardware. R10 camera, audio, mapper, media XML, original sensor HAL process service, ASH race correction, sensor seed and listener transport remain byte-for-byte unchanged. No system/persist write, no Codec2 registration, no new vendor path, no additional SELinux AV rules. No actual CCI worker integration or fake hardware capability.

## Exact input/output

| Item | Bytes | SHA256 |
|---|---:|---|
| R10 raw, immutable | 941215744 | `7eba7198b0a3dc5a881942973bba11bfc629b4951b2e2385728ede658720bcb4` |
| R11 raw candidate | 941215744 | `cbee76deca92dc292d0a350292afba577bbd901996eb7c8bea0ee6d7aab8c81f` |
| R10→R11 block delta | 131200 | `5bafc5508ec22892f2367f76cbb51c7327944fe036f57281bd0e0fd1680ca696` |
| R11→R10 inverse block delta | 131200 | `935bb3d9784612e31104a6dfe1a16d69b30f31f7f01700904a3379c94473cae4` |

Each delta has exactly 32 sorted records, each 4-byte LE raw byte offset aligned 4096 and 4096 bytes replacement data. No header and no gaps implied by the format. Whole base SHA and size MUST match before application; recompute complete output SHA. Inverse is valid only against exact R11 raw. Offline replay revalidates both full raw digests, both changed-block sets, record ordering and no extraneous or omitted records. Delta data may contain bytes derived from proprietary payloads, so never publish raw images or delta data in public source repository. Use only approved private delivery.

Manifest SHA `bbda8c15d5ed46310a55c8fa1620acf2aaac85a4ea6440666b716f8d624ccf00`. Reproducible ext4 write time 1798739800 frozen. R10 original ext4/raw data unchanged. Exact replacement list and new SHA in `manifest.json`:

* `/lib64/sensors.ssc.so` existing 2599 — independently audited, narrowly scoped **V2** exact ambient_light/proximity vptr reset recovery branch. One genuine SUID match + real deadline path, preserves reset on no-match, invokes original exception/error path. No combo_light: actual override starts worker before calling base without proven unwind. Stock CCI constructor/release remain unbounded; V2 corrects independent real bug but may not fix observed wake.
* `/bin/flame_ssc_gate` existing 3279 — A2 final reviewed same helper (incl `--watch-epoch`), real physical +1 epoch only/proactive and original dead recovery. 
* `/bin/flame_sscrpcd` existing 3280 — A2 final same existing listener, real registration/latches only.
* `/etc/init/init.flame618.rc` existing 3257; `/etc/init/vendor.sensors.sscrpcd.rc` existing 712 — exact A2 final RCs, no other service RC change.
* `/etc/selinux/vendor_property_contexts` existing 837 — R10 exact 16,869-byte prefix + reviewed recovery diagnostic 245B + proactive 590B in that order once. Final 17,704B SHA `a676d07ad5a01b2bb6166f8f407bca0ed058d1db4efd0e6ddadc92e6e42b28ae`. Six new exact nonpersist names with reused existing types only; no CIL or file_context changes. Gate can set ready type; vendor_init can set first-HAL type; listener both reads only; unrelated HAL/apps cannot set either.

## Reproduce with privately owned/authorized payloads (no artifacts supplied)

Tools pinned to e2fsprogs 1.47.2 (debugfs/e2fsck), Python 3. Set tool PATH and required library path. Use fresh distinct paths with available space for exactly one 898MiB raw clone + 96MiB reserve (plus payload + audit); no reflink assumption. Input R10 is never written. The frozen manifest validates all lengths/SHA and existing metadata before mutation. If anything mismatches, stop; do not repair an image automatically.

```
python -B prepare_payloads.py --base /owned/R10.img \
  --v2 /local/r11-ssc-wake-binary5 --a2 /local/r11-proactive-slpi2 \
  --diag /local/r11-slpi-diagnostics2 --out /fresh/private-inputs
python -B assemble.py --base /owned/R10.img --manifest manifest.json \
  --inputs /fresh/private-inputs/payloads --plan
python -B assemble.py --base /owned/R10.img --manifest manifest.json \
  --inputs /fresh/private-inputs/payloads --build \
  --dest /fresh/vendor_Flame_R23-F25-Camera-SSC-R11-STABILITY-DIAGNOSTIC.img \
  --out /fresh/audit --reserve-mib 96
python -B assemble.py --base /owned/R10.img --manifest manifest.json \
  --inputs /fresh/private-inputs/payloads --verify-existing \
  --dest /fresh/vendor_Flame_R23-F25-Camera-SSC-R11-STABILITY-DIAGNOSTIC.img \
  --out /fresh/audit
```

Assembly derived from previously reviewed R10 exact-existing-inode method: actual all-zero raw sparse clone, never host mount, no unlink/recreate/truncate. Use debugfs for on-disk block allocation/punch and size only; verify inode/uid/gid/mode/flags/project/link and xattrs, exact all other stats/maps; use readback physical maps and direct block writes only to payload-owned blocks. Allocation fsck and final full read-only fsck required. Whole inventory/delta verification proves no unchanged directory or file data block modified. Test suite covers synthetic delta forward/reverse corruption/reorder/truncation, symlink/alias/manifest refusal, ext4 grow/shrink/same metadata+xattrs and deterministic replay. Actual result: 3/3 tests, 3293 paths, 366 directories, 3300 raw EA values, 3005 mapped regular-file/directory records, 222400 protected original non-payload file/directory blocks, exact 6 modified inodes. All inode identities and mode/owner/group/flags/labels preserved; e2fsck -f -n exit 0; forward+inverse complete streaming replay exact. 

SELinux verification uses actual candidate old and new CIL/file_contexts bytes, exact new contexts and existing R10 combined audited policydb (offline only, not flashed). Exact R10 strict comparative had same historical 14 assertions/19 pairs, no new permission; R11 CIL identical, so strict behavior unchanged rather than claim CTS/strict green. `verify_policy.py` performs 105 effective permitted/denied checks across gate, listener, vendor_init, sensors/camera/audio HAL and untrusted app including actual service status property. No policydb in source or delivery.

## Source-only publication

Whitelist exactly `README.md`, `assemble.py`, `prepare_payloads.py`, `verify_policy.py`, `test_assembly.py`, `manifest.json`, `source.sha256`. No private inputs, .so or original data, compiled policydb, logs, raw images or deltas, bytecode/cache. Agent-specific source patches and code are separately reviewed and sourced. Do not publish derived binary data or private device logs. 
