#!/usr/bin/env bash
set -euo pipefail
r="${FLAME_WORK_ROOT:?set FLAME_WORK_ROOT}"
D="${FLAME_QEMU_TOOLS:?set FLAME_QEMU_TOOLS}"
export LD_LIBRARY_PATH="$D/lib/x86_64-linux-gnu"
image="$r/out/arch/arm64/boot/Image"
test -s "$image"
grep -q '^MODULES_AND_ABI_PASS ' "$r/module-build-end.txt"
test -s "$r/layout-verification/ramdisk.gz"
# Test actual assembled phone ramdisk against the existing private synthetic
# super/GPT disk. No attached device/network, no vendor data, no persistent writes.
cd "$r/qemu-smoke"
sha256sum -c scratch.sha
set +e
timeout 200 "$D/bin/qemu-system-aarch64" -L "$D/share/qemu" -machine virt,gic-version=3 -cpu max -smp 2 -m 1536 -nodefaults -nographic -no-reboot -serial stdio -monitor none -nic none \
 -device qemu-xhci,id=xhci -drive if=none,id=disk,file=scratch.raw,format=raw -device usb-storage,bus=xhci.0,drive=disk \
 -kernel "$image" -initrd "$r/layout-verification/ramdisk.gz" -append 'console=ttyAMA0 printk.devkmsg=on rdinit=/init msm.separate_gpu_kms=1 panic=2' > "$r/qemu-smoke/serial.txt" 2>&1
rc=$?
set -e
{
 echo "QEMU smoke exit=$rc (expected timeout only if fixture stays resident)"
 for s in 'FLAME-PROBE PID1_READY' 'V18 using PixelOS system-as-root' 'V18 CI DM NAMES OK' 'V18 CI FIRMWARE FSTAB OK' 'V18 CI CGROUP MIGRATION OK' 'V18 CI PID1 HANDOFF OK'; do grep -Fm1 "$s" serial.txt || { tail -50 serial.txt; exit 1; }; done
 if grep -Ei 'Unknown symbol|disagrees about version|invalid module format|CFI failure|Kernel panic|Unable to handle kernel|Internal error:|Oops:|BUG:' serial.txt; then exit 1; fi
 sha256sum -c scratch.sha
 echo 'QEMU RAM KIT SMOKE PASS'
} | tee "$r/qemu-smoke/result.txt"
# Independent ordinary native/compat ashmem test; NOT the phone ramdisk.
cd "$r/qemu-uapi"
set +e
timeout 160 "$D/bin/qemu-system-aarch64" -L "$D/share/qemu" -machine virt,gic-version=3 -cpu max -smp 2 -m 1024 -nodefaults -nographic -no-reboot -serial stdio -monitor none -nic none \
 -kernel "$image" -initrd "$r/qemu-uapi/initrd.gz" -append 'console=ttyAMA0 loglevel=6 rdinit=/init panic=2' > "$r/qemu-uapi/serial.txt" 2>&1
rc=$?
set -e
{
 echo "QEMU Ashmem UAPI exit=$rc"
 grep -F 'ASHMEM_QEMU_CHILD /bin/probe-a64 rc=0' serial.txt
 grep -F 'ASHMEM_QEMU_CHILD /bin/probe-a32 rc=0' serial.txt
 grep -E 'SUMMARY mode=QEMU ABI=64 .*kernel_UAPI=PASS' serial.txt
 grep -E 'SUMMARY mode=QEMU ABI=32 .*kernel_UAPI=PASS' serial.txt
 grep -F 'ASHMEM_QEMU_OVERALL=PASS' serial.txt
 if grep -Ei 'CFI failure|Kernel panic|Unable to handle kernel|Internal error:|Oops:|BUG:' serial.txt; then exit 1; fi
 echo 'QEMU ASHMEM UAPI PASS'
} | tee "$r/qemu-uapi/result.txt"
