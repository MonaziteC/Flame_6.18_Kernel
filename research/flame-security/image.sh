#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
set -euo pipefail
mkdir -p artifacts
# Use the same pinned input checks and negative module control as the VM job.
test "$(tail -1 research/qsee-build/build.sh)" = 'bash research/qsee-build/virt.sh'
sed '$d' research/qsee-build/build.sh > prepare-phone.sh
bash prepare-phone.sh
ccache --zero-stats
make -C phone-src ARCH=arm64 LLVM=1 'CC=ccache clang' O="$PWD/phone-out" -j"$(nproc)" Image
llvm-nm phone-out/vmlinux > phone-symbols
for sym in qcom_scm_qseecom_call flame_call_once flame_ion_register qseecom_probe citadel_probe; do
    grep -E " [Tt] $sym$" phone-symbols |tee -a artifacts/linked.txt
done
test -s phone-out/drivers/dma/qcom/gpi.o
test -s phone-out/drivers/spi/spi-geni-qcom.o
test -s phone-out/drivers/gpu/drm/sysfb/simpledrm.o
test -s phone-out/drivers/gpu/drm/drm_format_helper.o
cp phone-out/arch/arm64/boot/Image evidence/phone/{engineering.dtb,flame.config} kernel/artifacts/ACK_SHA artifacts/
cp phone-out/include/config/kernel.release artifacts/
echo "Engineering Image and matched DTB only. No ramdisk, no signed package. Do not combine with old duplicate SPI modules." > artifacts/README
(cd artifacts && sha256sum Image engineering.dtb flame.config kernel.release linked.txt ACK_SHA > SHA256SUMS)
echo FLAME_FULL_IMAGE_LINK_PASS
