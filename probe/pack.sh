#!/usr/bin/env bash
set -euo pipefail
mkdir -p root/{dev,sys,proc} kit
(cd kernel/artifacts && sha256sum -c SHA256SUMS)
(cd stage1 && sha256sum -c SHA256SUMS)
cd kernel/artifacts
test ! -s missing-builtins.txt
for k in EXT4_FS EROFS_FS VFAT_FS NLS_CODEPAGE_437 BLK_DEV_DM VT_CONSOLE DRM_MSM DRM_SIMPLEDRM SM_GPUCC_8150 DMABUF_HEAPS_SYSTEM PID_NS FRAMEBUFFER_CONSOLE QCOM_WDT WATCHDOG_HANDLE_BOOT_ENABLED DEVTMPFS BLK_DEV_INITRD RD_GZIP USB_CONFIGFS_ACM USB_CONFIGFS_F_FS USB_F_FS PSTORE PSTORE_CONSOLE PSTORE_RAM SCSI_UFS_QCOM ZRAM QCOM_Q6V5_PAS QCOM_Q6V5_MSS ATH10K_SNOC BT_HCIUART_QCA; do grep -Fx "CONFIG_$k=y" flame.config; done
grep -Fx 'CONFIG_WATCHDOG_OPEN_TIMEOUT=0' flame.config
grep -Fx 'CONFIG_CMDLINE=""' flame.config
test "$(fdtget sm8150-google-flame.dtb /soc@0/remoteproc@2400000 status)" = disabled
for addr in 4080000 8300000 17300000; do
  test "$(fdtget sm8150-google-flame.dtb /soc@0/remoteproc@$addr status)" = okay
done
cd ../..
test "$(fdtget artifacts/probe.dtb /soc@0/remoteproc@2400000 status)" = disabled
for addr in 4080000 8300000 17300000; do test "$(fdtget artifacts/probe.dtb /soc@0/remoteproc@$addr status)" = okay; done
(cd drivers && sha256sum -c SHA256SUMS)
mkdir -p root/drivers
cp drivers/*.ko root/drivers/
bash probe/check-spi-payload.sh artifacts/probe.dtb root/drivers

initflags=()
if [[ ${FLAME_SECURITY_BUILTIN:-0} = 1 ]]; then initflags=(-DFLAME_SECURITY_BUILTIN); fi
if grep -Fxq CONFIG_ARM_QCOM_CPUFREQ_HW=y kernel/artifacts/flame.config; then
    test ! -e root/drivers/qcom-cpufreq-hw.ko
    initflags+=(-DFLAME_CPUFREQ_BUILTIN)
else
    test -s root/drivers/qcom-cpufreq-hw.ko
fi
aarch64-linux-gnu-gcc "${initflags[@]}" -Os -Wall -Wextra -Werror -static -s probe/init.c -o root/init
curl -fsSL --retry 3 https://raw.githubusercontent.com/B-Con/crypto-algorithms/master/sha256.c -o sha256.c
curl -fsSL --retry 3 https://raw.githubusercontent.com/B-Con/crypto-algorithms/master/sha256.h -o sha256.h
echo '4cbc93d30c28cee2a056d6f52cbce6e66ff9450f1d712ee4f59761b9b4486fad  sha256.c
a946e621775fd8251624e77d19f25407c4b6074ab780027e5797b77c7acf79b5  sha256.h' | sha256sum -c -
for url in https://github.com/madler/zlib/releases/download/v1.3.1/zlib-1.3.1.tar.gz https://zlib.net/fossils/zlib-1.3.1.tar.gz https://sources.buildroot.net/zlib/zlib-1.3.1.tar.gz; do
  if curl -fsSL --retry 2 "$url" -o z.tgz && echo '9a93b2b7dfdac77ceba5a558a580e74667dd6fede4585b91eefb60f03b72df23  z.tgz' | sha256sum -c -; then break; fi
done
echo '9a93b2b7dfdac77ceba5a558a580e74667dd6fede4585b91eefb60f03b72df23  z.tgz' | sha256sum -c -
mkdir ziplib
tar -xzf z.tgz --strip-components=1 -C ziplib
(cd ziplib && CC=aarch64-linux-gnu-gcc AR=aarch64-linux-gnu-ar ./configure --static && make -j4 libz.a)
aarch64-linux-gnu-gcc -I. -Os -Wall -Wextra -Werror -static -s probe/lp.c sha256.c -Iziplib ziplib/libz.a -o root/mount-android
aarch64-linux-gnu-readelf -h root/init | grep AArch64
rm -f root/ramcfg.ext4
mkfs.ext4 -q -F -b 4096 -I 256 -O ^has_journal -N 32 -E root_owner=0:0 root/ramcfg.ext4 512K
(cd root && find . -print0 | sort -z | cpio --null -o -H newc --owner=0:0) | gzip -9n > ramdisk.gz
gzip -9n -c kernel/artifacts/Image > Image.gz
cp stage1/1-loader.img kit/
python3 mkbootimg/mkbootimg.py --header_version 2 --base 0x10000000 --kernel_offset 0x8000 --ramdisk_offset 0x1000000 --dtb_offset 0x1f00000 --pagesize 4096 --kernel Image.gz --ramdisk ramdisk.gz --dtb artifacts/probe.dtb --cmdline 'console=tty0 loglevel=7 firmware_class.path=/android/vendor/firmware printk.devkmsg=on androidboot.hardware=sm8150 androidboot.hardware.platform=sm8150 androidboot.slot_suffix=_b androidboot.boot_devices=soc@0/1d84000.ufshc androidboot.mode=normal androidboot.baseband=msm androidboot.memcg=1 loop.max_part=7 rdinit=/init clk_ignore_unused pd_ignore_unused fw_devlink=permissive panic=30' -o kit/2-ram.img
python3 probe/verify.py
cp probe/README.md kit/
(cd kit && sha256sum *.img > SHA256SUMS)
