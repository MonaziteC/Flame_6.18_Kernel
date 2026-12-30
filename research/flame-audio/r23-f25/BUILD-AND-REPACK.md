# R23-F25 Reproducible Build, Verification & 2-Stage U-Boot RAM Repack

## 1. Prerequisites & Toolchain
- Upstream ACK base: `https://android.googlesource.com/kernel/common` at commit `3dd93d5f1d922d5aa97103f2322c46b724c62e17` (`android17-6.18`).
- Compiler used for verified F25 build: `Debian clang version 19.1.7 (3~deb12u1)`, `ld.lld-19`, `llvm-ar`, `llvm-nm`, `llvm-objcopy`, `llvm-objdump`, `llvm-readelf`, `llvm-strip`.
- Host tools: `python3`, `patch`, `gzip`, `make`, `pahole` (or detached baseline `.BTF` wrapper for incremental relinks).

## 2. Reconstruct Exact F25 Source Tree
```bash
mkdir -p ack_f25
curl -L -sS "https://android.googlesource.com/kernel/common/+archive/3dd93d5f1d922d5aa97103f2322c46b724c62e17.tar.gz" | tar -xz -C ack_f25
bash research/flame-audio/r23-f25/apply-f25-baseline.sh ack_f25 research/flame-audio/r23-f25/patches
```

If starting from an already-integrated R23-F18 tree instead:
```bash
patch -d ack_f18 -p1 --batch --fuzz=0 < research/flame-audio/r23-f25/f18-to-f22.patch
patch -d ack_f18 -p1 --batch --fuzz=0 < research/flame-audio/r23-f23/f22-to-f23.patch
patch -d ack_f18 -p1 --batch --fuzz=0 < research/flame-audio/r23-f25/f23-to-f25.patch
```

## 3. Clean Full Build
```bash
mkdir -p out_f25
cp research/flame-audio/r23-f25/build/.config out_f25/.config
make -C ack_f25 O="$(pwd)/out_f25" ARCH=arm64 LLVM=1 LLVM_IAS=1 olddefconfig
make -C ack_f25 O="$(pwd)/out_f25" ARCH=arm64 LLVM=1 LLVM_IAS=1 -j"$(nproc)" Image.gz qcom/sm8150-google-flame.dtb
```

### Incremental Relink Note (When Rebuilding Only Modified `.o` Files Against an Existing GKI `out/`)
Do **not** run top-level `make Image.gz` against an existing ACK `clang-21` `out/` tree using `clang-19` (triggers `gendwarfksyms: dwarf_get_units failed`). Instead:
1. Compile each modified `.c` using its saved `.<obj>.o.cmd` line with `clang-19` (do not inject `___kcrctab+`; `.vmlinux.export.o` already holds all `18,870` CRCs).
2. Update the affected thin `built-in.a` archive with `llvm-ar rcsT`.
3. Invoke `scripts/link-vmlinux.sh` with `PAHOLE=<btf-wrapper>` and `RESOLVE_BTFIDS=./tools/bpf/resolve_btfids/resolve_btfids`, then `llvm-strip --strip-debug`, `llvm-objcopy -O binary -R .comment -S`, and `gzip -n -f -9`.

## 4. Mandatory Binary Invariant Verification
Before packing any boot image, verify:
- `llvm-readelf -SW out_f25/vmlinux.unstripped`:
  - `__kcrctab` size == `75480` (`18,870` CRCs matching `vmlinux.symvers` / ramdisk `.ko`)
  - `.BTF` size == `8889502`
  - `.BTF_ids` size == `4616`
- `init_task` size == `4736` (`0x1280`)
- `cpu_switch_to` disassembly matches baseline
- `sm8250_flame_late_probe` contains `#0x330` (`816`, `0.0 dB`)

## 5. Repack 2-Stage U-Boot RAM Boot Kit (`2-ram.img`)
Pixel 4 (`flame`) Linux 6.18 RAM boot MUST use the 2-stage U-Boot sequence (`01-Boot-F25.cmd` -> `kit\Probe.ps1 -Boot`: `1-loader.img` -> wait for U-Boot fastboot -> `2-ram.img`).

```bash
python3 research/flame-audio/r23-f25/repack-f25-ram.py \
    --base-kit <path-to-existing-u-boot-kit-dir> \
    --kernel-gz out_f25/arch/arm64/boot/Image.gz \
    --out-zip Flame-R23-F25-ProtectedPCM0dB-RAM.zip
```
