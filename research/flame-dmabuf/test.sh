#!/usr/bin/env bash
set -euo pipefail
root=$PWD
k=$root/kernel/artifacts
(cd "$k" && sha256sum -c SHA256SUMS)
rev=$(cat "$k/ACK_SHA")
test "$rev" = 3dd93d5f1d922d5aa97103f2322c46b724c62e17
git init -q common
git -C common fetch --depth=1 https://android.googlesource.com/kernel/common "$rev"
git -C common checkout --detach FETCH_HEAD
mkdir -p out tiny/dev mod
cp "$k/flame.config" out/.config
build() { make -C common ARCH=arm64 LLVM=1 O="$root/out" -j4 "$@"; }
build olddefconfig
diff -u "$k/flame.config" out/.config
build modules_prepare
cp "$k/Module.symvers" out/
cp common/drivers/firmware/qcom/qcom_tzmem.h mod/
cp probe/qseecom-preflight/qsee-dmabuf-range.[ch] research/flame-dmabuf/{window-ci.c,stage.[ch],flame-window.[ch]} mod/
printf 'obj-m := window.o\nwindow-y := qsee-dmabuf-range.o flame-window.o stage.o window-ci.o\n' > mod/Makefile
build M="$root/mod" modules
for api in qcom_tzmem_alloc qcom_tzmem_free; do
    llvm-nm -u mod/window.ko | grep -E " U $api$"
done
cp mod/window.ko tiny/
sudo apt-get install -y gcc-aarch64-linux-gnu libc6-dev-arm64-cross
aarch64-linux-gnu-gcc -Wall -Werror -static -Os research/flame-dmabuf/init-test.c -o tiny/init
(cd tiny; find . -print0|cpio --null -o -H newc --owner=0:0) |gzip -n >tiny.gz
timeout 90 qemu-system-aarch64 -machine virt,gic-version=3 -cpu max -smp 2 -m 1536 -nodefaults -nographic -no-reboot -serial stdio -monitor none -nic none \
 -kernel "$k/Image" -initrd tiny.gz -append 'console=ttyAMA0 rdinit=/init panic=2' |tee window.log
grep -F 'FLAME GENERIC TZMEM ALLOC EXHAUST REUSE PASS' window.log
grep -F 'FLAME B2 DMA ATTACH MAP UNMAP DETACH x2 PASS' window.log
grep -F 'FLAME ARM64 DMABUF WINDOW PASS' window.log
! grep -E 'BUG:|WARNING: CPU|Kernel panic' window.log || exit 1
