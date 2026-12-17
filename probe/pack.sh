#!/usr/bin/env bash
set -euo pipefail
mkdir -p root/{dev,sys,proc} kit
(cd kernel/artifacts && sha256sum -c SHA256SUMS)
(cd stage1 && sha256sum -c SHA256SUMS)
cd kernel/artifacts
test ! -s missing-builtins.txt
for k in VT_CONSOLE FB_SIMPLE FRAMEBUFFER_CONSOLE QCOM_WDT DEVTMPFS BLK_DEV_INITRD RD_GZIP USB_CONFIGFS_ACM SCSI_UFS_QCOM; do grep -Fx "CONFIG_$k=y" flame.config; done
grep -Fx 'CONFIG_CMDLINE=""' flame.config
for addr in 2400000 4080000 8300000 17300000; do
  test "$(fdtget sm8150-google-flame.dtb /soc@0/remoteproc@$addr status)" = disabled
done
cd ../..
(cd drivers && sha256sum -c SHA256SUMS)
mkdir -p root/drivers
cp drivers/*.ko root/drivers/
aarch64-linux-gnu-gcc -Os -Wall -Wextra -Werror -static -s probe/init.c -o root/init
aarch64-linux-gnu-readelf -h root/init | grep AArch64
(cd root && find . -print0 | sort -z | cpio --null -o -H newc --owner=0:0) | gzip -9n > ramdisk.gz
gzip -9n -c kernel/artifacts/Image > Image.gz
cp stage1/1-loader.img kit/
python3 mkbootimg/mkbootimg.py --header_version 2 --base 0x10000000 --kernel_offset 0x8000 --ramdisk_offset 0x1000000 --dtb_offset 0x1f00000 --pagesize 4096 --kernel Image.gz --ramdisk ramdisk.gz --dtb kernel/artifacts/sm8150-google-flame.dtb --cmdline 'console=tty0 loglevel=6 rdinit=/init clk_ignore_unused pd_ignore_unused fw_devlink=permissive panic=10' -o kit/2-ram.img
python3 probe/verify.py
cp probe/README.md kit/
(cd kit && sha256sum *.img > SHA256SUMS)
