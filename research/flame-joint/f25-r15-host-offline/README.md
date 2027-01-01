# Flame F25 R15 joint qualification: public host and reproducible offline assembly source

This companion checkpoint preserves the host-side one-shot qualification and offline image assembly from the R15 development kit. It complements the existing R15 kernel/Airbrush/FTM5 patch set (`research/flame-joint/f25-r15-joint`), passive public Codec2 source (`research/flame-venus/f25-r15-public-c2`), and camera NEON change (`research/flame-camera/f25-r15-neon-nv12`). It is **source-only, not a flashable package, not an Android hardware pass**. No proprietary vendor contents, compiled binaries, keys, boot IDs, device-specific evidence, real runtime locks, signed calibration, images or test logs are included.

## Qualification design retained

- The matched 6.18 R15 RAM boot keeps all unchanged CPIO records; rebuild all 108 modules and verify 5,849 CRC imports and all split BTF against the actual linked kernel. The eight early KOs must bear the same new release and match reviewed hashes. The Venus DT starts disabled. Airbrush cold-ID is separate, explicitly authorized, and never auto-powered.
- The vendor changes exactly two old regular inodes (camera core, one XML Include) and adds six narrow files (separate HIDL1.0 service executable, RC, VINTF fragment, XML, and two seccomp files). No modification to SELinux CIL/file/property contexts, QTI default service, stock codec declarations, stock VINTF manifest, system, slot A, persist or other partitions. The separately registered AVC service is low priority, initially passive, and only qualifies the observed constrained baseline 320×192/8fps envelope. No hardware encoder, all-codec, HDR+, or automatic boot enable claim.
- The host path performs one reviewed boot-local gate/core/decoder sequence; a unique staging directory is separate from the irreversible attempt markers. The actual kernel owns the Airbrush and Venus mutual exclusion/PM guards. Host checks exact same boot/framework, live SSC challenges, actual wake/lock state, immutable module hashes, GREADY, strict exclusive DMA and signed HFI initialization. It does not turn successful enumeration into a frame claim. A local host receipt is not hardware proof.
- The public proof requires actual existing HIDL registration, mediacodec process UID, SELinux domain and camera DAC group, an exact allowed property context and process-epoch token, actual standard app UID and explicit codec selection, 24 distinct verified image rows/PTS, EOS, stop, release and an independent actual firmware END. Missing service identity/evidence stops qualification before dispatch. No duplicate physical attempt or synthetic frame proof is permitted. Optional processed Camera2 proof and read-only GNSS HAL status are distinct from RAW/GCam/video/fix claims. The temporary keep-awake wrapper restores the same user's original settings; ordinary suspend stability remains a separate result.

## Local reproduction and privacy boundary

Use an isolated Linux build workspace and a local Windows PowerShell 5.1+ device-test kit only after review. Keep **all populated manifests, firmware/vendor DSOs, ROM images, raw partition bytes, exact runtime pins, generated evidence locks and assembled packages private**. Build kernels using the separately referenced exact F25 baseline and R15 source patches; use the prior reviewed stock RAM parser and ext4 assembly helper from repository history. Do not use a random parser or a different kernel/module tree. The ext4 helper must be the reviewed source that supports `inventory`, `st`, `eavalues`, `mapping`, `install_existing`, and `fsck` (e.g. the earlier `research/flame-sensors/f25-r11-vendor-base-assembly/assemble.py`), with compatible e2fsprogs 1.47.2 tools. The RAM parser is the preceding reviewed `research/flame-venus/f25-raphael-repack/repack.py`. These scripts accept explicit local inputs; they do not fetch or mount a vendor image.

All `--reviewed-lock-sha256` (or similarly named) options must identify a separate, independently verified private manifest. Generating a convenient self-consistent hash is not independent review. The examples below use **placeholder paths only**, not valid locks, and cannot authorize device actions. Use `--help` for each command. An incomplete or mismatched render fails closed.

### 1. Rebuild and reprove the RAM image

`repack_ram.py` requires the previous reviewed R13 host ZIP, its boot parser, the new exact Kbuild output, eight external early modules, one manual gate module, actual direct cold-ID DTB, the full CRC/ABI and BTF receipts, and a reviewed local manifest. It also independently reads the actual linked AArch64 ELF note section, checks the Image/Image.gz pair and every module's exact hash, then recomposes and verifies the Android v2 container. With no `--output`, it verifies in memory without writing new boot images.

```sh
python3 repack_ram.py \
  --r13-zip LOCAL_R13.zip --stock-parser LOCAL_REVIEWED_PARSER.py \
  --kbuild-out LOCAL_KBUILD --early-dir LOCAL_EARLY --late-dir LOCAL_GATE \
  --dtb LOCAL_R15.dtb --abi-receipt LOCAL_ABI.json --btf-receipt LOCAL_BTF.json \
  --reviewed-lock LOCAL_RAM_LOCK.json --reviewed-lock-sha256 REVIEWED_SHA256 \
  --output NEW_PRIVATE_RAM_DIR
```

Private RAM lock schema `r15-ram-repack-private-v1` requires: `release`, `stock_parser_sha256`, `r13_zip_sha256`, `base_ram_sha256`, `loader_sha256`, `kernel_gz_sha256`, `vmlinux_sha256`, `vmlinux_symvers_sha256`, `module_symvers_sha256`, `config_sha256`, `kernel_notes_sha256`, `dtb_sha256`, `abi_sha256`, `btf_sha256`, `ram_sha256`, `ram_bytes`. The two receipt schemas are the independently reviewed `actual_modules` per-name hash/CRC/kind set from the real kernel build, and per-module split BTF result. Never substitute another build's receipts. The R15 release must be the exact F25 `f25-r15-joint` release; this is not a generic boot image patcher for another handset.

### 2. Assemble the exact vendor delta offline

`assemble_vendor.py` requires a privately reviewed `r15-vendor-no-cil-private-v1` manifest, the reviewed ext4 helper, and authorized local inputs. The `base` is either `{kind: raw, path: ...}` for the exact R13 raw image, or `{kind: zip-delta-chain, zip: ..., zip_sha256: ..., member: ..., deltas: [...]}`, with each approved historical row `{zip, zip_sha256, member, sha256}`. The private manifest also contains the exact original/target and forward/inverse hashes, physical image size, record count and initial/final free block/inode counts; camera path and old/new file hashes/size; old main XML SHA; six input paths/lengths/hashes; the exact protected path/hash set; ext4 helper source hash and deterministic offline filesystem time. All field names are validated in the source, and only the exact six new paths and two old inode replacements are accepted.

```sh
python3 assemble_vendor.py \
  --reviewed-lock LOCAL_VENDOR_LOCK.json --reviewed-lock-sha256 REVIEWED_SHA256 \
  --audit-source LOCAL_REVIEWED_EXT4_AUDIT.py \
  --e2fsprogs-root LOCAL_APPROVED_TOOL_ROOT --output NEW_PRIVATE_VENDOR_DIR
```

The raw image is copied into an anonymous in-memory descriptor, never mounted or overwritten. All old inode metadata/xattrs and unchanged data mappings are checked; exact protected files are re-read. Existing SELinux context entries are retained, not extended. Full `e2fsck -f -n` runs before/after. A forward and inverse block-delta are emitted and replayed in memory, with whole-image SHA verification and no changed protected data block. The local destination contains only the private delta pair and audit receipts. A target differing from the independently reviewed expected target is rejected; no new permissive policy or precompiled policy is added.

### 3. Render private, fail-closed host scripts

`host/` retains the final reviewed logic, including camera proof, continuous sensor guard, explicit public proof and keep-awake wrapper. All immutable runtime/build digests, including device-observed sensor table identity, are deliberately unresolved `__PIN_...__`; Common/candidate/runner/release lock placeholders are also unresolved. Never directly execute a public template or replace a guard with an unchecked arbitrary hash. The public templates do not supply any usable runtime lock, binary, calibration or private device identity.

`render_host.py` requires a separately reviewed `r15-host-source-render-v1` local JSON with `pins`, `release_lock_sha256`, `candidate_lock_sha256`, and `rendered_sha256` (a per-file digest map of **all 12** reviewed final host sources). `pins` contains exactly the placeholder suffixes discovered in the templates and validated digest/numeric types. Use the exact privately approved `release-lock.json`, `candidate-lock.json`, and local artifact tree. It checks the matched release/vendor pair, all 13 candidate payloads, exact RAM kit and forward delta bytes, then derives Common/runner/pinned script digests and compares each resulting script with the independent reviewed source digest. It outputs only the local host files, not the private locks or binaries.

```sh
python3 render_host.py \
  --reviewed-pins LOCAL_HOST_LOCK.json --reviewed-pins-sha256 REVIEWED_SHA256 \
  --release-lock LOCAL_RELEASE.json --candidate-lock LOCAL_CANDIDATE.json \
  --artifact-dir LOCAL_ARTIFACTS --output NEW_PRIVATE_HOST_DIR
```

The public source knows the reviewed file names and schema, not the user's private input values. Complete the local independent source review before rendering. The candidate lock must pair actual kernel release, disabled pre-enumeration DT, profile 456, exactly 13 files and vendor payload hashes; the release lock carries the reviewed R13 base, R15 target, delta geometry/size, and exact loader/RAM pair. Preserve the R13 source image. The rendered `Flash.ps1` build-only action remains offline; any later flash requires original bootloader/fastbootd identity and the explicit user confirmation word. Restore uses the exact R13 image and matching old RAM kit.

### 4. Reproduce the private ZIP

`seal_archive.py` accepts the 12 rendered host scripts and 18 locally approved artifact/document files. Its separately reviewed package JSON schema `r15-private-package-v1` contains `files` (the exact 30 paths, each `sha256` and `bytes`), `zip_sha256`, `zip_bytes`. It never copies unrelated contents of the artifact directory. Output is a predictable 31-entry private ZIP, including a generated SHA256SUMS. Omit `--output` to verify in memory without emitting a file.

```sh
python3 seal_archive.py \
  --rendered-host LOCAL_RENDERED_HOST --artifact-dir LOCAL_ARTIFACTS \
  --reviewed-package-lock LOCAL_PACKAGE_LOCK.json --reviewed-package-lock-sha256 REVIEWED_SHA256 \
  --output LOCAL_PRIVATE_R15.zip
```

## Offline reproducibility record

The redacted templates were tested by rendering them with the independently approved private local manifests: all 12 resulting host files were **byte-for-byte identical** to the reviewed qualification archive's corresponding files. The generic RAM script re-created that exact new boot container in memory, including all 108 module identities and the 8/9 CPIO split. The generic ext4 script independently reconstructed the exact reviewed R13 base and reproduced the exact previously approved R15 raw target and reversible forward/inverse deltas, with full fsck and protected-metadata readback. The archive sealer independently reproduced the exact 31-member previously approved private ZIP. These are offline build/assembly checks only; they do not prove physical PMIC, public Android codec frames, camera behavior or location fix. Do not upload populated private inputs, receipts, resulting images or captured device logs to the repository.
