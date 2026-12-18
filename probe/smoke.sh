#!/usr/bin/env bash
set -euo pipefail
python3 probe/fixture.py
sha256sum scratch.raw > scratch.sha
timeout 200 qemu-system-aarch64 -machine virt,gic-version=3 -cpu max -smp 2 -m 1536 -nodefaults -nographic -no-reboot -serial stdio -monitor none -nic none \
  -device qemu-xhci,id=xhci -drive if=none,id=disk,file=scratch.raw,format=raw -device usb-storage,bus=xhci.0,drive=disk \
  -kernel kernel/artifacts/Image -initrd ramdisk.gz -append 'console=ttyAMA0 rdinit=/init msm.separate_gpu_kms=1 panic=2' 2>&1 | tee serial.txt
grep -F 'FLAME-PROBE PID1_READY' serial.txt
grep -F 'FLAME-PROBE STORAGE_RO' serial.txt
grep -F 'FLAME-PROBE TIMER_REBOOT' serial.txt
grep -F 'sda1' serial.txt
grep -m1 -F 'mods=0,0,0,0,0' serial.txt
grep -m1 -F 'more=0,0,0,0' serial.txt
grep -m1 -F 'binder=8' serial.txt
grep -m1 -F 'cpu_mask=3 ' serial.txt
for expected in 'bionic=ok ndk_api=30 binder_ndk=8' meta_a=primary meta_b=backup a_init=1 b_init=1 a_linker=symlink a_hal=100 system_a=ext4 system_ext_a=ext4 vendor_a=ext4 product_a=ext4 system_b=ext4 scan=done joined=15 gpu_fw=0 ram_binder=8 ram_hwbinder=8 ram_vndbinder=8 apex_runtime=0 apex_art=0 toybox=0 init_rpc=ok dalvik=0 exec7=done; do
  grep -Fq "$expected" serial.txt || { echo "Missing $expected"; exit 1; }
done
sha256sum -c scratch.sha
