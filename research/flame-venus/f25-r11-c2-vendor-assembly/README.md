# R11 optional local Codec2 proof – exact vendor addition

**Not registered as a codec, not a production service, not device-tested.** The final R11 image contains the independently reviewed R11 stability/diagnostic six existing-inode replacements and exactly one added standalone local debug-only proof executable. It exercises real native Venus/Codec2 through actual existing mapper/allocator APIs only after native real-frame/PTS/END proof, same boot/kernel/actual hardware node and an existing once-only root debug gate. No codec advertisement, no XML, no HAL init service, no VINTF or SELinux CIL/file-context change, no forced hardware enable, no software fallback or user camera capability claim. Public Android MediaCodec integration is separate. Existing authorized root debug domain and global SELinux Enforcing are preconditions; no relabel, no new permission, no production-domain claim. Existing debug su type is permissive; ordinary enforcing-domain AV denies generic vendor file execution and video-device read/write, so this is not evidence that a production media domain could execute the same path. Normal allocator/mapper service find and binder call allowed; actual runtime proof required.

Exact local proof ELF 982000 bytes SHA `037085f4bd9ba9de8249b8c6e9093a8242c8015010a060e611ebe200146ffe33`, no GNU Build-ID, AArch64 PIE, /system/bin/linker64, NX/BIND_NOW/RELRO; no RPATH. The eight direct vendor dependency hashes equal exact R10/R11 actual and R9 linked references, liblog/libm/libc are public platform direct dependencies. No library copied and actual namespace launch still requires physical proof. Exact manifest SHA `28f8fb66d30a470adc54c3baeb692f91d5257c20edacad49288da841517263da`.

New `/vendor/bin/flame_c2_probe` (raw path /bin/flame_c2_probe) inode 3295, regular 0755 uid0/gid2000, flags 0x80000, single security.selinux EA bytes exactly `u:object_r:vendor_file:s0\0`. Existing ordinary generic executables checkpoint_gc, dumpsys, logwrapper, vndservice have exactly same mode/owner/group/label; no special HAL exec context is used. Vendor-specific file contexts unmatched for this name as those examples. Existing /bin inode28/mode0751/root:shell/label and two directory block mappings unchanged. Actual existing final dirent offset244 (flame_sscrpcd) rec_len3852 changed to24, new entry at268 pointing3295 rec_len3828, name flame_c2_probe; only 22 bytes differ in old directory block8269, exact bytes including remaining slack verified. All old stats/maps/xattrs/entries unchanged. Free inode first3295; no other added paths or data block overlap.

| Raw/delta | Bytes | SHA256 |
|---|---:|---|
| Immutable R10 raw | 941215744 | 7eba7198b0a3dc5a881942973bba11bfc629b4951b2e2385728ede658720bcb4 |
| Immutable R11 raw | 941215744 | cbee76deca92dc292d0a350292afba577bbd901996eb7c8bea0ee6d7aab8c81f |
| Final R11 optional C2 raw | 941215744 | de743d2b6d080799cecf02640bd499903d28e0b7dfa2b6598604eb2786394419 |
| R10→final direct 274 records | 1123400 | 0e1ed1cd0160467d6ee7fa1571fee9d9251c12b17abf9cc32c3b1a135ac5ff80 |
| Final→R10 inverse 274 records | 1123400 | 0c98b62e7f8cdfc6c50a6bf393cb22f03818a58b9e89710dbe97fdf83169069e |
| R11→final 246 records | 1008600 | 351f1fdfbaa87a2883df2df7d581bfadf7dec6fd5d0dff71d6a02f1277d3c88b |
| Final→R11 246 records | 1008600 | 1e98ec2a439f642b2bb60a23d83d28e4cd35d56677631ee6ac9ccf294640ca84 |

**Actual offline checks PASS.** One isolated sparse clone only, no mutation of R10/R11. e2fsprogs 1.47.2 `e2fsck -f -n` exit0 for both source images and actual target. Final 3294 paths vs 3293, 3301 EAs vs3300, 3006 mapping records vs3005, added inode 239 new data blocks. All actual old inode stats (including /bin) and all old file/directory mappings, raw xattr bytes, and old directory entries exact. Only raw /bin entry block allowed to change besides new file and normal allocation metadata. Each direct/step delta replay complete exact SHA in both directions, no delta touches protected old data blocks. Type/label/permission and dependencies verified independently in actual source/target; private delivery only. Format record=4-byte little endian aligned byte offset +4096 target block, no header. Use only exact matching base full SHA before application; verify target full SHA. Inverse only from exact final target. Source R11 retains the prior strict historical comparison (14 assertion / 19 pairs no new) and 105 effective AV checks because policy unchanged here.

Reproduce with privately owned reviewed ELF and exact R10/R11. Source depends on exact R11 existing-inode assembly source SHA a7bb8ccb35ca95fcebe492f6ca3fe43390f9a86090f1fe6f83a8fecfc2051235 and e2fsprogs 1.47.2, Python 3, readelf. Freeze write time 1798740200, no mount. Plan (no output) by calling this script with input options only. Build with `--build --dest /fresh/vendor_Flame_R23-F25-Camera-SSC-R11-OPTIONAL-C2-PROOF.img --out /fresh/audit`, or independently read-only inspect existing target and all deltas with `--verify-existing --dest ... --out ...`. Input options:

```
python -B assemble_optional.py --r10 /owned/R10.img --r11 /owned/R11.img \
  --r11-assembly-source /reviewed/r11-vendor-assembly5/assemble.py \
  --manifest manifest.json --elf /reviewed/flame_c2_probe
```

Host storage reserve must cover independent exact clone ~895 MiB plus 96 MiB and payload/audit, not guessed from ext4 free space. Synthetic-only ext4 fixture confirmed ordinary write creates new mode/uid/gid/label and leaves old directory inode metadata unchanged, e2fsck passes. Actual full artifact proof above is stronger than synthetic.

Source-only whitelist: `README.md`, `assemble_optional.py`, `manifest.json`, `source.sha256`. Do not publish original proprietary dependencies, user logs, raw images, deltas, compiled ELF, compiled policy or private audit data. Direct proof source has separate review and whitelist.
