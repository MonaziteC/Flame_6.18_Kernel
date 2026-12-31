# R12 local C2 diagnostic vendor replacement

**Offline verification, not device acceptance.** This R12 variant changes only existing /vendor/bin/flame_c2_probe (raw /bin/flame_c2_probe) in the exact R11 combined diagnostic image. No new files, global Codec2 registration, media XML, VINTF, service, audio, camera, sensor or SELinux change. Hardware requires actual native decoder/END and local C2 success; existing root-only debug gate, not production. Do not publish original proprietary material, raw, delta, ELF, device logs or audit DB.

Existing inode3295 mode0755 root:shell uid0/gid2000 flag0x80000, exact generic vendor_file SELinux byte EA, and timestamps/link count/other metadata preserved. Old ELF 982000B SHA037085f4bd9ba9de8249b8c6e9093a8242c8015010a060e611ebe200146ffe33; reviewed revised 992512B SHA633c8df48e1f252a29c977a8387cba90878456e980176c2d04c76e0bebc35c66. Exact AArch64 PIE/NX/NOW/RELRO/normal linker64, no BuildID, no RPATH, existing 7 actual vendor direct deps SHA pinned (no new dependencies; original HIDL direct dependency removed). Exact manifest SHA2791219919436daa66f18701fd2992a79a7eb1fecd844b88e15750bf7c83a686.

| Artifact | Bytes | SHA256 |
|---|---:|---|
| R11 combined immutable raw | 941215744 | de743d2b6d080799cecf02640bd499903d28e0b7dfa2b6598604eb2786394419 |
| R12 local proof raw | 941215744 | 3af36e3bcd16db00ed597148ca0d18d6d75e3f94c21f51b1113bc8b696b2810b |
| R11→R12 direct delta 248 records | 1016800 | cc6a7f230f748efa7ecb6ddaa7779f3bb2f438edc624887b50850f84d13acf77 |
| R12→R11 exact inverse 248 records | 1016800 | 4dcaa175cd55bd4d2b8acbdf0929657176c5495a9e2956f0800c6457ebaa0cac |

Each record is 4-byte little-endian raw aligned byte offset + 4096 bytes complete replacement block, no header. Apply only to exact matching complete base SHA/size, then verify full target SHA. Full forward/inverse replay actual byte equality and exact changed block set proven. Inverse only against exact R12 raw.

Uses prior independently audited existing-inode assembler source SHA a7bb8ccb35ca95fcebe492f6ca3fe43390f9a86090f1fe6f83a8fecfc2051235, e2fsprogs 1.47.2, readelf and Python3. One independent sparse clone with actual all-zero raw holes only. Offline deterministic write time1798742000. Old extents preserved, existing logical138 sparse hole gets one new block133169, new logical240–242 allocated133171–133173, existing extent tree expanded with new metadata block133170. No inode recreation/truncation. Allocation and final full read-only fsck exit0. Full actual inventory 3294 paths,366 dirs,3301 EAs,3006 maps, only one file length/data/map changed, all old stat/xattr/map and protected file/dir data blocks untouched except reviewed probe. Original R11 exact SHA checked again after both deltas.

Reproduce with privately owned exact R11 and actual reviewed revised root-only ELF; no inputs shipped by this source repo.

    python -B assemble_r12.py --base /owned/R11-combined.img --r11-assembly-source /reviewed/r11-vendor-assembly5/assemble.py --audit-base

    python -B assemble_r12.py --base /owned/R11-combined.img --r11-assembly-source /reviewed/r11-vendor-assembly5/assemble.py --manifest manifest.json --elf /reviewed/flame_c2_probe --plan

    python -B assemble_r12.py --base /owned/R11-combined.img --r11-assembly-source /reviewed/r11-vendor-assembly5/assemble.py --manifest manifest.json --elf /reviewed/flame_c2_probe --build --dest /fresh/vendor_Flame_R23-F25-Camera-SSC-R12-C2-PROBE-DIAGNOSTIC.img --out /fresh/audit --reserve-mib 96

Use --verify-existing (instead of --build) for read-only full actual verification.

Source-only whitelist: README.md, assemble_r12.py, manifest.json, source.sha256. No provisional manifest, binary, proprietary reference, raw, delta, private logs or caches.
