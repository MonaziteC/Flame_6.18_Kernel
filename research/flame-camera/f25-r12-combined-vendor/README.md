# R12 combined C2 + physical AGC trial: exact existing inode replacement

Offline source recipe; only /lib64/libcamera.so inode 3285 changes from the
already independently audited R12 C2-only image. The actual kernel trial's
SOF parameter remains default-off. No RAW capability, physical SOE, codec
registration or new HAL/IPA/system permissions are added.

Immutable R11 combined SHA de743d2b6d080799cecf02640bd499903d28e0b7dfa2b6598604eb2786394419.
Original R12 C2-only SHA 3af36e3bcd16db00ed597148ca0d18d6d75e3f94c21f51b1113bc8b696b2810b;
the original 248-record direct forward and inverse deltas remain intact.
The generated C2-only raw was reused under explicit approval after verifying
both original full direct replays and virtual reconstruction. A durable
recovery journal records exact paths and hashes before mutation. On failure,
reconstruct exact original C2-only raw into the same allocation from immutable
R11 + pinned forward delta; do not modify R11. A process interruption can
be recovered explicitly with --recover following journal verification.

Actual final target 941215744B SHA
9df0ee77bcc23d4096ab5096705e786da0fb50768f30b1c59de9e688713aea1b.

| Delta | Records | Bytes | SHA256 |
|---|---:|---:|---|
| R11 combined → final |590|2419000|f66cd6849bcb32dc7c3a7fa6f14934e1a4c83c3cbd0c85ddb0dbf3b7f5e13f20|
| final → R11 combined |590|2419000|936a3c32657c4d6f320d8d50395ccc04b5b2cd2c8a46502c4328463148dfb42f|
| original R12 C2 → final |346|1418600|8ad7f0a3f8a24ef9b02e5f18a296b83e9c0c9d75f1cd842dabf5b1c80dfb6598|
| final → original R12 C2 |346|1418600|86e21a9eaa56463ad903bd360ae6184804cd4e4cfeb8170374d19a8875f2ae41|

Each record is little-endian uint32 byte offset plus 4096 replacement bytes.
The actual image assembly checked all 3294 paths, 366 directories, 3301 raw
xattrs, 3006 maps (3005 unchanged), unchanged non-target inode stats and data
blocks; the exact replacement manifest preserves provider, HAL, signed IPA,
metadata, and direct dependencies. Both actual direct R11 replays and virtual
original R12 replays verified full raw SHA and byte equality. Read-only
e2fsck -fn clean. Inverse original C2 delta still reconstructs R11.

Prerequisites: exact previously audited R11/R12 assembly sources (pinned by
SHA in assemble.py), matching raw images and exact A3 reviewed libcamera.so.
No raw images, proprietary libraries, APKs, user logs or audit-only binaries
are part of this source package. --plan performs read-only preflight.
--build reuses only the named generated recoverable R12 raw allocation under
explicit root approval; no clone or deletion of R11. Requires local debugfs
and e2fsck 1.47.2 (same prior validated tooling) on PATH and matching shared
libraries. Production kernel, system, audio, SELinux, and persist untouched.
