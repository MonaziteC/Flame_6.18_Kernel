# Canonical SSC r2 verified build checkpoint

Retains paired RAM build `6.18.39-4k-g3dd93d5f1d92-dirty-ashmem-rust-slpi`, 2-ram SHA256 b388a416471f45dcec02400f4ba655eae2c392225ea3f733973c9abc31d4beb2. The actual phone booted that kernel and returned the SLPI manual marker 1, but had the old vendor mounted; no Camera2 or physical SSC event acceptance is claimed.

Corrected the actual platform sysfs paths for the worker and gate using canonical Flame bus name soc. Original runtime RC behavior is unchanged. The released test vendor differs from the prior combined candidate at exactly three of 3294 paths: two ARM64 helper executables and the vendor CIL. No other path, content, metadata, audio, camera, physical persist, or Android system change. Independent full strict policy build with all neverallow assertions exited 0. 100224 old/new permission checks preserve the 278 original lawful leaf permissions with zero losses; old readers' xperm and audit behavior match. 18 path fixtures, existing 65 host fixtures, prior 279 AV/SDSP/CHRE checks, 54 mock ADB collector calls, ARM64 ELF dependency and IPA signing checks passed. Read-only e2fsck and full ZIP extraction hash verified. No CI, no device action. This is a test candidate requiring actual paired vendor_b+RAM boot and empirical Android SensorService and Camera2 testing.

Artifact hashes:
- vendor_Flame_R23-F15d-Camera-SSC-r2.img (941215744 bytes): 954759aa95818bdb95fa63c55ac12c8c087da9d85028816fa867d8eb1d06339e
- Flame-R23-F15d-Camera-SSC-r2-Vendor.zip (385836115 bytes): bbf26b370a4c4e61f7193c0236bbdb50de7b7330dda5713014c723f4983c5d0a
- flame_slpi_start: 0aa51018b7236dfa4129948503e30fea1d94da686ab4168fb08c5d7d47193e6a
- flame_ssc_gate: 66690c1d1b78ff882a33030ae6629b779ab617f7ae9e4e3f914de96c488f672f
- installed vendor CIL: fcba2d35513aa8e467189e4205c3b0bb60a375b3ea6039b7558b6174a1a9748d
- Collect-Camera-SSC-Combined.ps1: fb611ff925476f1ef907f3e9505493c7803d9ffc3f1c8fa905da155a3ae891c3

Proprietary files, images, and user logs are not published.
