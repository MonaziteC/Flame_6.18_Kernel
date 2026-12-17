#!/usr/bin/env bash
set -euo pipefail
rev=0c42ac323aea8368b0624e405ded403351022df2
git init -q loader
git -C loader fetch --depth=1 https://gitlab.com/andrewgigena/u-boot.git "$rev"
git -C loader checkout --detach FETCH_HEAD
test "$(git -C loader rev-parse HEAD)" = "$rev"
mkdir -p stage1
cd loader
envfile=board/qualcomm/qcom-phone.env
sed -i 's/^preboot=.*/preboot=/; s/^bootcmd=.*/bootcmd=run fastboot/' "$envfile"
export CROSS_COMPILE=aarch64-linux-gnu-
make O=build qcom_defconfig qcom-phone.config sm8150-google-flame.config
cfg=build/.config
scripts/config --file "$cfg" -e ENV_IS_NOWHERE --set-val USB_GADGET_VENDOR_NUM 0x18d1 --set-val USB_GADGET_PRODUCT_NUM 0x4ee0
off="FASTBOOT_FLASH FASTBOOT_OEM_RUN FASTBOOT_OEM_BOARD FASTBOOT_UUU_SUPPORT CMD_USB_MASS_STORAGE EFI_CAPSULE_ON_DISK EFI_CAPSULE_FIRMWARE_RAW EFI_RUNTIME_UPDATE_CAPSULE"
for k in $off; do scripts/config --file "$cfg" -d "$k"; done
make O=build olddefconfig
for k in $off; do if grep -q "^CONFIG_$k=y" "$cfg"; then echo "unexpected $k"; exit 1; fi; done
for k in ENV_IS_NOWHERE USB_FUNCTION_FASTBOOT CMD_FASTBOOT USE_DEFAULT_ENV_FILE; do grep -Fx "CONFIG_$k=y" "$cfg"; done
make O=build -j4
python3 - <<'PY'
from pathlib import Path
data=Path("build/u-boot-nodtb.bin").read_bytes()
assert bytes.fromhex("1201000200000000d118e04e000000000001") in data
print("Verified fastboot device descriptor 18d1:4ee0")
PY
cp build/u-boot.dtb ../stage1/loader.dtb
cp "$cfg" ../stage1/uboot.config
strings build/u-boot-nodtb.bin | grep -Fx 'bootcmd=run fastboot'
if strings build/u-boot-nodtb.bin | grep '^preboot=scsi'; then exit 1; fi
cd ../stage1
usb=/soc@0/usb@a6f8800/usb@a600000
fdtput -t s loader.dtb "$usb" dr_mode peripheral
fdtput -d loader.dtb "$usb" usb-role-switch
test "$(fdtget loader.dtb "$usb" dr_mode)" = peripheral
gzip -n -9 -c ../loader/build/u-boot-nodtb.bin > loader.gz
cat loader.gz loader.dtb > loader.payload
python3 ../mkbootimg/mkbootimg.py --header_version 0 --base 0 --kernel_offset 0x8000 --pagesize 4096 --kernel loader.payload -o 1-loader.img
sha256sum 1-loader.img loader.dtb uboot.config > SHA256SUMS
