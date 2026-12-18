#!/usr/bin/env bash
set -euo pipefail
truncate -s 32M scratch.raw
echo 'label: dos
start=2048,size=32768,type=83' | sfdisk scratch.raw
sha256sum scratch.raw > scratch.sha
timeout 200 qemu-system-aarch64 -machine virt,gic-version=3 -cpu max -smp 2 -m 1536 -nodefaults -nographic -no-reboot -serial stdio -monitor none -nic none \
  -device qemu-xhci,id=xhci -drive if=none,id=disk,file=scratch.raw,format=raw -device usb-storage,bus=xhci.0,drive=disk \
  -kernel kernel/artifacts/Image -initrd ramdisk.gz -append 'console=ttyAMA0 rdinit=/init panic=2' 2>&1 | tee serial.txt
grep -F 'FLAME-PROBE PID1_READY' serial.txt
grep -F 'FLAME-PROBE STORAGE_RO' serial.txt
grep -F 'FLAME-PROBE TIMER_REBOOT' serial.txt
grep -F 'sda1' serial.txt
grep -m1 -F 'mods=0,0,0,0,0' serial.txt
grep -m1 -F 'more=0,0,0,0' serial.txt
grep -m1 -F 'binder=8' serial.txt
grep -m1 -F 'cpu_mask=3 ' serial.txt
sha256sum -c scratch.sha
