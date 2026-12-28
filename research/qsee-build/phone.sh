#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
set -euo pipefail
root=$PWD
d=research/qsee-build
git clone -q --local --no-checkout common phone-src
git -C phone-src checkout -q --detach "$(cat kernel/artifacts/ACK_SHA)"
shopt -s nullglob
for p in "$root"/patches/{android,sm8150,flame,drivers}/*.patch; do
    git -C phone-src apply "$p"
done
python3 "$d/phone.py"
patch --batch --fuzz=0 -d phone-src/drivers/spi -p1 < probe/geni-gpi-cs.patch
python3 probe/test-geni-gpi-cs.py phone-src/drivers/spi/spi-geni-qcom.c phone-src/drivers/dma/qcom/gpi.c phone-src/include/linux/dma/qcom-gpi-dma.h phone-src/include/linux/bitfield.h
patch -d phone-src -p1 < research/graphics/0001-simpledrm-accept-android-linear-abgr8888.patch
patch -d phone-src -p1 < research/graphics/0002-simpledrm-accept-android-linear-bgra8888.patch
mkdir -p phone-out evidence/phone
q=phone-src/arch/arm64/boot/dts/qcom
cat dts/sm8150-google-flame.dts probe/citadel.dtsi "$d/flame-security.dtsi" > "$q/sm8150-google-flame.dts"
cpp -nostdinc -Iphone-src/include -Iphone-src/include/uapi -I"$q" -undef -D__DTS__ -x assembler-with-cpp "$q/sm8150-google-flame.dts" > phone-out/board.pp
dtb=evidence/phone/engineering.dtb
dtc -I dts -O dtb -o "$dtb" phone-out/board.pp 2>evidence/phone/dtc.log || { tail -12 evidence/phone/dtc.log; exit 1; }
bash scripts/check-dtb.sh "$dtb"
get(){ fdtget -t "$1" "$dtb" "$2" "$3"; }
pool=/reserved-memory/memory@9e800000
test "$(get s / model)" = 'Google Pixel 4'
test "$(get s /flame-qseecom compatible)" = google,flame-qseecom
test "$(get x /flame-qseecom memory-region)" = "$(get x "$pool" phandle) $(get x /reserved-memory/flame-ta phandle)"
test "$(get x /reserved-memory/flame-ta size)" = "0 1000000"
fdtget -p "$dtb" /reserved-memory/flame-ta |grep -x reusable
cc -std=c11 -Wall -Werror "$d/test-ion.c" -o phone-out/test-ion
phone-out/test-ion
test "$(get x "$pool" reg)" = '0 9e800000 0 1400000'
test "$(get s "$pool" compatible)" = shared-dma-pool
fdtget -p "$dtb" "$pool" |grep -x no-map
spi=/soc@0/geniqup@8c0000/spi@898000
test "$(get s "$spi" status)" = okay
test "$(get s "$spi/citadel@0" compatible)" = google,citadel
test "$(get u "$spi/citadel@0" spi-max-frequency)" = 1200000
[[ $(get u "$spi/citadel@0" irq-gpios) == *" 119 0" ]]
[[ $(get u "$spi/citadel@0" reset-gpios) == *" 59 0" ]]
cp kernel/artifacts/flame.config phone-out/.config
# Retain the tmpfs security xattrs used by Android restorecon on RAM mounts.
phone-src/scripts/config --file phone-out/.config -e QCOM_GPI_DMA -e SPI_QCOM_GENI -e TMPFS -e TMPFS_XATTR -e DRM_PANIC --set-str DRM_PANIC_SCREEN kmsg
phone(){ make -s -C phone-src ARCH=arm64 LLVM=1 O="$root/phone-out" -j4 "$@"; }
phone olddefconfig
cp phone-out/.config evidence/phone/flame.config
for key in QCOM_TZMEM_MODE_GENERIC QCOM_GPI_DMA SPI_QCOM_GENI QCOM_SCM DMABUF_HEAPS_SYSTEM DMA_DECLARE_COHERENT COMPAT TMPFS TMPFS_XATTR DRM_PANIC; do
    grep -x "CONFIG_$key=y" phone-out/.config
done
grep -x 'CONFIG_DRM_PANIC_SCREEN="kmsg"' phone-out/.config
objs=(drivers/firmware/qcom/{qcom_scm,qcom_scm-smc}.o drivers/dma-buf/heaps/system_heap.o drivers/dma/qcom/gpi.o drivers/spi/spi-geni-qcom.o)
phone drivers/misc/flame_security/ "${objs[@]}" 2>&1 |tee evidence/phone/build.log
(cd phone-out; ld.lld -r --whole-archive drivers/misc/flame_security/built-in.a --no-whole-archive "${objs[@]}" -o ../evidence/phone/security.o)
llvm-nm evidence/phone/security.o > evidence/phone/symbols.txt
for sym in qcom_scm_qseecom_call flame_call_once flame_is_system_buffer flame_ion_register flame_ion_buffer qseecom_probe citadel_probe; do
    grep -E " [Tt] $sym$" evidence/phone/symbols.txt
done
echo 'Phone-config relocatable link. No installable boot image or on-device HAL result.' > evidence/phone/README
echo FLAME_SECURITY_ARM64_LINK_PASS
