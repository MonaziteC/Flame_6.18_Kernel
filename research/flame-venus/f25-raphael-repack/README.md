# Flame Venus independent experimental RAM repacker — source only

No new RAM image has been built by this work. Only the actual R7 template was read and validated, and deliberately small synthetic ARM64 metadata/CPIO fixtures were packed inside temporary directories then deleted. Neither original R7/R8 kit nor any partition, handoff9.h, prepare.py, loader or system file was touched.

The script pins exact R7 loader+RAM+config, exact old three nonempty component hashes, and the independently reviewed **direct disabled DTB** 385d97e70b1569cae9af9eb215e7f7012760fb0850f6ceeca0949771ac90139b. It will not accept staged DT or an updated DT without deliberate reviewed source pin replacement. New candidate requires unique experimental kernel release containing "venus" (not R7/R8). CONFIG_VIDEO_QCOM_VENUS=m must select CONFIG_OF_DYNAMIC=y; IRIS and OF_OVERLAY stay unset; only these two config changes and optional explicitly Venus-named CONFIG_LOCALVERSION are permitted. All existing config protections and ABI choices match the pinned R7 config.

## Actual inputs and source boundaries

- Base R7 boot v2 RAM = 4bdd74448adb1ab9a36cabdadeaf0f81efa1ce8c84d71b1c598c11f25cdeb5c8.
- Loader = 0d59ef26bbf70e63d68a53dd1d30cab0590c1a7315c6183d2a0a216bb731badc byte-identical.
- R7 DTB 118721 bytes; direct DTB 120057 bytes (+1336, adds one 4096-byte padded page).
- Exactly 17 original CPIO records: 8 early KO records replaced, 9 records kept byte-for-byte, including init, mount-android, ramcfg.ext4, names/order, nonmodule metadata and data. No gate, Venus core, decoder, encoder or other additional module is permitted in early CPIO. Keep late manual modules in a **separate explicit kit**, never modules.load or vendor auto-load.
- Only boot header bytes 8..11 (kernel size), 16..19 (ramdisk size), 1648..1651 (DTB size) and 576..595 (Android boot SHA1 ID) can change. Addresses, page size, v2 header size, original command line, sensor flag, extra commandline, recovery/second blank sections, padding verified.
- Validate actual new ARM64 Image and Image.gz equal after decompression, exact release marker, exact release/vermagic and old metadata name/dependency signature of each of eight new KO, BTF+BTF.base, and every __versions CRC against actual same-build Module.symvers. No previous R7 KO, unresolved/stale Module.symvers, extra auto-load, corrupted input, mismatching pinned DT may pass.
- Read-only verify independently rereads new image, verifies actual loader/inner parts/immutable header bytes, all CPIO raw records and actual SHA256SUMS, produces verification JSON. No fastboot, adb, dd, mount, flashing or partition tool in the script.

## Execution only after the independent full build and explicit packaging decision

Replace paths with the actual matching experimental build. Use LOCALVERSION=-f25-venus-... (or explicitly Venus-named CONFIG_LOCALVERSION). Do not use stable R7 out with only external test KOs. The new out must be the **complete** new Image + .config + Module.symvers + all boot modules built against it. New --early-modules directory must contain exactly the eight original boot modules, nothing else.

    R7KIT=/path/to/existing/R7/kit
    R7CONFIG=/path/to/exact/R7/out/.config
    NEWOUT=/path/to/independent/venus/out
    EARLY=/path/to/eight-matched-early-modules
    DT=/path/to/f25-venus-dt/direct.candidate.dtb
    LOCK=/path/to/reviewed-venus-build.sha-lock.json
    DEST=/path/to/new-experimental-kit  # must not exist

    # Read-only exact R7 base validation:
    python3 repack.py check-base --base-kit "$R7KIT" --base-config "$R7CONFIG"

    # Read-only validate all new inputs; print proposed exact SHA lock to review:
    python3 repack.py inspect --base-kit "$R7KIT" --base-config "$R7CONFIG" \
      --out "$NEWOUT" --early-modules "$EARLY" --direct-dtb "$DT" > "$LOCK.proposed"

    # Independent reviewer checks proposed lock against actual full build manifest,
    # exact frozen source patch, experimental kernel release and DT gate proof.
    # Only after reviewer approval, save it as LOCK. No modifications since inspection.

    # Explicit later packaging: new directory, refuses overwrite; emits Image container only.
    python3 repack.py pack --base-kit "$R7KIT" --base-config "$R7CONFIG" \
      --out "$NEWOUT" --early-modules "$EARLY" --direct-dtb "$DT" \
      --lock "$LOCK" --dest "$DEST"

    # Independent read-only verification of emitted bytes:
    python3 repack.py verify --base-kit "$R7KIT" --base-config "$R7CONFIG" \
      --out "$NEWOUT" --early-modules "$EARLY" --direct-dtb "$DT" \
      --lock "$LOCK" --kit "$DEST"

Result will contain 1-loader.img, 2-ram.img, REPACK-VERIFICATION.json and SHA256SUMS (last completion file). Never use a partially produced kit. No automatic boot or write. A successful repack verification says only that bytes/config/module ABI match; actual RAM boot, stable desktop/audio/SSC, direct gate GREADY, signed PAS/CP/HFI and real hardware frames are independent later steps.

## Offline tests performed

- Actual pinned R7 loader/boot image/config read-only check succeeded: correct v2 layout, part hashes, original 17 CPIO paths and eight original module ELF metadata. See actual-r7-base-audit.json.
- PYTHONDONTWRITEBYTECODE=1 python3 test_repack.py: synthetic round-trip and 28 negative cases. Rejects existing destination, bad original loader/RAM/config/checksum, wrong direct DT, old release KO, wrong CRC, malformed ELF, changed dependency, missing BTF, forbidden early gate/core, corrupt gzip, Venus built-in, OF_DYNAMIC absent, OF_OVERLAY enabled, modified global SMMU policy, mismatched/duplicate JSON lock, corrupt boot ID/padding/cmdline, changed loader, tampered init and altered/extra module CPIO with recomputed valid boot ID, wrong candidate DT even with recomputed boot ID.
- Synthetic test data is not an actual bootable executable and no real new RAM package exists.

Safe source-only handoff: repack.py, test_repack.py, this README. Base audit JSON and test result log are offline evidence, not binary deliverables.
