#!/usr/bin/env bash
set -euo pipefail
python3 probe/fixture.py
sha256sum scratch.raw > scratch.sha
mkdir -p ci-usb/drivers
cp drivers/{dummy_hcd,cdc-acm}.ko ci-usb/drivers/
cp ramdisk.gz virtual.gz
(cd ci-usb && find drivers -type f | cpio --quiet -o -H newc --owner=0:0) | gzip -n >> virtual.gz
timeout 200 qemu-system-aarch64 -machine virt,gic-version=3 -cpu max -smp 2 -m 1536 -nodefaults -nographic -no-reboot -serial stdio -monitor none -nic none \
  -device qemu-xhci,id=xhci -drive if=none,id=disk,file=scratch.raw,format=raw -device usb-storage,bus=xhci.0,drive=disk \
  -kernel kernel/artifacts/Image -initrd virtual.gz -append 'console=ttyAMA0 rdinit=/init msm.separate_gpu_kms=1 panic=2' 2>&1 | tee serial.txt
grep -F 'FLAME-PROBE PID1_READY' serial.txt
grep -F 'search=explicit exit=0' serial.txt
grep -F 'V18 using PixelOS system-as-root' serial.txt
grep -F 'V18 PID1 exec /system/bin/init selinux_setup' serial.txt
grep -F 'V18 CI PID1 HANDOFF OK' serial.txt
grep -F 'V18 reboot observer registered' serial.txt
grep -F 'V18 restart request pid=1' serial.txt
grep -F 'V18 boot: ' serial.txt | grep -F 'fixture reboot test'
grep -F 'V18 CI CGROUP MIGRATION OK' serial.txt
grep -E 'V18 (early capture closed|CDC retained)' serial.txt
grep -F 'V18 t=' serial.txt
! grep -F 'V18 configfs cleanup incomplete' serial.txt || exit 1
sha256sum -c scratch.sha

grep -F 'V18 CI DM NAMES OK' serial.txt


grep -F 'V18 CI CDC ROUNDTRIP OK' serial.txt
