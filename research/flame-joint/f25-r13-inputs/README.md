# F25 joint candidate: private-input recovery and transport

Host-side, Linux / Python 3.11+. No device communication. Use the user's original saved ZIPs locally; do not upload raw/delta/ELF, target files, keys or logs to a public repository.

1. Check the exact seven original release ZIPs (R4, R5, R7, R8, R9, R10 and R11) **and** F25 reproducible source ZIP, then the 37 R11 kit entries, its paired candidate/release and historical ABI receipts:
   `python3 -B verify_originals.py /owned/zips`
2. Use existing repository `research/flame-venus/f25-r12-vendor-assembly/replay_r11.py /owned/zips /private/fresh/R11.img`. Its output must be 941215744 bytes and SHA-256 `de743d2b6d080799cecf02640bd499903d28e0b7dfa2b6598604eb2786394419`. No extra R6 delta applies to this chain.
3. Optional actual transport regression: `python3 -B verify_originals.py /owned/zips --prove-transport-with-r11 /private/fresh/R11.img`. Reconstructs R10 from the original compressed R4 and five layers in memory (no additional raw image), compares R10/R11, replays both forward/inverse streams, and requires byte-for-byte equality to R11's historical 274-record forward delta (SHA-256 `0e1ed1cd0160467d6ee7fa1571fee9d9251c12b17abf9cc32c3b1a135ac5ff80`).
4. Extract only the eleven real AArch64 vendor link inputs and previous R11 ELF: `python3 -B recover_inputs.py /private/fresh/R11.img ../../flame-venus/f25-r12-c2-first-au/TARGET-PINS.json /private/fresh/r11-elf-inputs`. Destination must not exist. The source is opened read-only, never mounted; outputs are pinned against the exact reviewed manifest (Git blob plus SHA-256), arch and file SHA. This does **not** provide a platform liblog, platform headers, link objects, private signing key, or a newer Codec2 ELF.
5. To generate transport only **after** a separately built and independently audited candidate raw is available: `python3 -B block_delta.py /private/fresh/R11.img /private/fresh/R13.img REVIEWED_R13_FULL_SHA256 /private/fresh/transport`. The script checks both complete raw inputs and tests the forward and inverse direct replay in temporary output before publishing it. No original modification. `python3 -B test_transport.py -v` exercises malformed or aliased inputs, overwrite refusal, exact block placement and independent replay.

## Do not confuse these images

| raw | what it proves | SHA-256 |
|---|---|---|
| R11 joint original | base used here | de743d2b6d080799cecf02640bd499903d28e0b7dfa2b6598604eb2786394419 |
| archived R12 C2-only | only local C2 probe changed | 3af36e3bcd16db00ed597148ca0d18d6d75e3f94c21f51b1113bc8b696b2810b |
| archived R12 joint | R12 C2 probe + checked physical AGC camera library | 9df0ee77bcc23d4096ab5096705e786da0fb50768f30b1c59de9e688713aea1b |

These checks do not build or accept kernel/Android ELFs, AVB signatures, a replacement for the new kernel/module ABI receipt, or evidence of phone operation. The ext4 inode/catalog, permissions, signed IPA and protected components must independently pass the existing assembler checks before a release may consume its raw transport. A correct old signed camera IPA is not a new signed HAL, and a local C2 proof is not global MediaCodec registration. No production Airbrush power/enumeration or CHRE runtime is enabled here.

## Recovered target inputs and staged candidate

`python3 -B fetch_aosp_liblog.py /private/fresh/liblog.so` retrieves exactly the versioned arm64 Android 17 system library used at *link* time. It reads only byte ranges from the official public AOSP build 17174557 target-files ZIP (643735 archive bytes for the verified run). It refuses a full download and requires the precise member name, compressed and uncompressed sizes, architecture and SHA-256. This is not a system-image change and the DSO must not be repackaged in vendor.

`python3 -B assemble_paced.py /source/Flame_6.18_Kernel /owned/R11.img /private/flame_c2_probe` is read-only preflight. Requires exact e2fsprogs 1.47.2 and readelf; source audit helpers are pinned to the original commit bdcf68cd32c02c84356c6b2c170e9cdbec7f9c90. Only the real paced AArch64 probe (994680 B, SHA ea328f004ce60a9a8b036c2987bdf2e86a9833a7e28075e38b526bf564d1ad21) is accepted. Add `--output /private/fresh/path` to create an isolated diagnostic image, direct and inverse deltas, and audit receipts, with no device access or changes to the source. For subsequent same-target rebuild, pass `--expected-output-sha256 <independently reviewed full digest>`.

This intermediate targets one existing R11 inode only and preserves all R11 camera/IPA bytes; it is not an R12 camera/SSC/Airbrush release, bootable kit, public Codec2 implementation or hardware acceptance. Do not relabel the previous R11 kernel or attach an old RAM image; the new local component requires the exact independently built R12 kernel and per-boot native proof. Follow the ordinary one-boot host flow only after independently reviewed complete release artifacts exist.

For a single one-pass image incorporating physical AGC, add `--reviewed-camera /private/actual-A3/libcamera.so` to the same command. Both real existing inodes (3295, 3285) are then independently checked against their old layout/label, both new ELFs against pinned identities, and all non-target paths, old data maps, consumers and signed IPA bytes against the source. Only exact 1398560-byte AA688086… A3 is accepted. An unavailable or unreviewed camera binary is not “built” by this option. Unchanged R11 camera remains explicit without the option. Kernel and hardware acceptance are separate.
