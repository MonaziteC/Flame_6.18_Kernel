# Pixel 4 (`flame`) Linux 6.18 Audio — R23-F25 Verified Working Baseline

- **Target**: Google Pixel 4 (`flame`, SM8150), PixelOS 17 (`PixelOS_flame-17.0-20261213-2010`, unlocked `slot b`), SELinux `Enforcing`.
- **Kernel Base**: ACK `android17-6.18` (`3dd93d5f1d922d5aa97103f2322c46b724c62e17`), version string `6.18.39-4k-g3dd93d5f1d92-dirty`.
- **Compiler**: `Debian clang version 19.1.7 (3~deb12u1)` (`LLVM=1`, `LLVM_IAS=1`, `ld.lld-19`).
- **Paired Vendor (not uploaded)**: `vendor_Flame_R23-F15.img` (`a592ec9f59cf13412f067faaa1d200abd5b2f0312812b7ba4ed280e54d26c66d`), zero Android `/system` or Framework changes.
- **Real-Device Result**: **R23-F25 booted on Pixel 4 (`flame`) and produced audible stereo speaker output out of the box** while keeping full ADSP `CORE V3` global topology registration, dual CS35L36 VI feedback protection, stock board limits (`0.0 dB` / `10000 mV` / `3700 mA`), `temp_warn_thld = 1`, and masked hardware readback intact.

## 1. Root Cause Diagnosed on F24 & Fixed in F25

Fresh-boot `dmesg` on F23 proved `gen=1` completed `CORE V3`, `TX_CFG/ON`, `RX_CFG/ON`, `AFE RX/TX SET`, and `TX START ACK`, then failed 12 ms later at `Flame normal VI trigger cmd=1 ret=-5` (`-EIO`). F24 logged the exact CS35L36 mismatch on both amplifiers (`4-0040` and `4-0041`):

```text
[  117.132598] qcom-q6afe aprsvc:service:4:4: Flame AFE protected TX START ACK
[  117.143361] cs35l36 4-0041: Flame expect mismatch reg=0x6000 val=0x0000b980 mask=0x00003ff8 exp=0x00000000
[  117.149581] cs35l36 4-0040: Flame expect mismatch reg=0x6000 val=0x0000b980 mask=0x00003ff8 exp=0x00000000
[  117.152006] snd-sm8250 sound: Flame normal VI trigger cmd=1 ret=-5
```

- Every preceding check in `cs35l36_flame_vi_route_locked()` passed on both chips.
- `sm8250_flame_late_probe()` unconditionally overwrote `Top/Bottom Digital PCM Volume` (`reg=0x6000`) to `FLAME_DIGITAL_MAX = 608` (`-26 dB`, raw `0x730`, reg `0x0000b980`) and stripped `SNDRV_CTL_ELEM_ACCESS_WRITE`, colliding with `cs35l36_flame_vi_route_locked()` expecting `CS35L36_SAFE_PCM_REG = 0x000` (`0.0 dB`, ALSA `816`).
- **Fix**: When `CONFIG_SND_SOC_QDSP6_FLAME_RESEARCH` is enabled and `data->flame_binding` is present, `sm8250_flame_late_probe()` sets `Top/Bottom Digital PCM Volume` and `platform_max` to `FLAME_PROTECTED_PCM_0DB = 816` (`0.0 dB`, raw `0x000`), while preserving `608` (`-26 dB`) for unprotected fallback, read-only volume locks, analog gain `0` until protected open, and all CS35L36 safety checks.

## 2. Reproducible Patch Chain (Two Equivalent Paths)

### Path A: Incremental Chain from R23-F18 (Verified `--fuzz=0` Byte-for-Byte)
Apply in strict order on top of an integrated R23-F18 tree:
1. [`f18-to-f22.patch`](f18-to-f22.patch) — Bridges the missing F19–F22 source delta (`pkt_size`, `stage_sent`, generalized `flame_apr_prepare(572/1340/4200)`, and `stage == 1 || stage == 2` quiescent NACK handling in `flame-protected-afe.h`, `flame-audio-owner.c`, `q6afe.c`).
2. [`../r23-f23/f22-to-f23.patch`](../r23-f23/f22-to-f23.patch) — Reverts F21/F22 remoteproc defer hack, integrates RX-group-before-SET + cookie cleanup hardening, adds permanent-NACK latch, and adds bounded `audio_diag` sysfs.
3. [`f23-to-f25.patch`](f23-to-f25.patch) — Adds F24 CS35L36 register mismatch diagnostics, silences 1 Hz `CORE V3 Ready` spam, wires TX/RX START & Cirrus progress counters, and applies the F25 `sm8250_flame_late_probe()` protected `0.0 dB` PCM fix.

### Path B: Complete 5-Patch Baseline Directly from Clean `ACK_REF 3dd93d5f1d922d5aa97103f2322c46b724c62e17`
Applying `01`–`05` sequentially with [`apply-f25-baseline.sh`](apply-f25-baseline.sh) (`patch -p1 --fuzz=0`) on clean `ACK_REF 3dd93d5f1d922d5aa97103f2322c46b724c62e17` reproduces all 191 modified/added files byte-for-byte identically to the compiled F25 source tree:
- `patches/01-dts-bindings-core-fs.patch` (28 files, 128,143 B)
- `patches/02-drm-panel-camera-peripherals.patch` (51 files, 614,079 B)
- `patches/03-flame-security-qseecom-ion.patch` (30 files, 469,250 B)
- `patches/04-audio-flame-new-subsystems.patch` (67 files, 541,643 B)
- `patches/05-audio-qdsp6-codec-machine-f25.patch` (15 files, 519,059 B)

*(Large files `patches/01..05`, `build/.config`, and `build/vmlinux.symvers` are verified against [`SHA256SUMS`](SHA256SUMS) and packaged in `Flame-R23-F25-Reproducible-Baseline.zip` for direct drop-in to `research/flame-audio/r23-f25/`.)*

## 3. Verified Binary Invariants & Artifact Checksums

- `__kcrctab`: `75,480` bytes (`18,870` exported symbol CRCs, byte-for-byte identical to baseline/ramdisk).
- `.BTF`: `8,889,502` bytes; `.BTF_ids`: `4,616` bytes; `init_task`: `4,736` bytes (`0x1280`); `cpu_switch_to`: identical to baseline.
- `sm8250_flame_late_probe` disassembly verified to load `#0x330` (`816`, `0.0 dB`).

| Artifact | Size (bytes) | SHA-256 |
| --- | ---: | --- |
| `Image` | 56,567,728 | `fa49a87f73d3d40830481d4fa569cfafe2ce8e94bed21fe575ab8a90d095beb3` |
| `Image.gz` | 21,251,947 | `e4b248a9d276f98ee90b40ab5ec8e43b1055dadfabf9c5bc56280651c76296fd` |
| `dtb` (embedded in `2-ram.img`) | 117,767 | `4754302c5ca655647340736b4de58df9c2a90927a1335877b35c08ba85f03009` |
| `ramdisk` (embedded in `2-ram.img`) | 2,965,306 | `a443971b11c758ff10c6abff660d82165e8fbc74f3a3a223744b3f1e8cdaa0b1` |
| `2-ram.img` (boot v2 SHA1 `d9d859adc2f23c1aa3b864c188ee3790a000d559`) | 24,342,528 | `19def6de88aceada676add2132501a73ffd2c02e50c2d33ee5f09e6b6790430d` |
| `1-loader.img` (U-Boot stage 1) | 610,304 | `0d59ef26bbf70e63d68a53dd1d30cab0590c1a7315c6183d2a0a216bb731badc` |
| `Flame-R23-F25-ProtectedPCM0dB-RAM.zip` | 24,613,630 | `7417344023e5ad855c9327b063d2c3ffdc539624ee282100be28aa2feed94ec9` |
| `vendor_Flame_R23-F15.img` (paired vendor, not uploaded) | — | `a592ec9f59cf13412f067faaa1d200abd5b2f0312812b7ba4ed280e54d26c66d` |
| `.config` | 252,747 | `2feba701fbe7241914d53871af7c6f3dc437a7b5d03cadb5842eb9e690eff20e` |
| `vmlinux.symvers` (`18,870` symbols) | 1,162,673 | `3c4cd5d3334eca86a168ca7de4f07e1d0fb7f848f6920aaace7509e7d767f5f3` |

See [`BUILD-AND-REPACK.md`](BUILD-AND-REPACK.md) for exact build, binary verification, and 2-stage U-Boot RAM kit repacking commands.
