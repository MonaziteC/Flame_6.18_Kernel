#!/usr/bin/env bash
set -euo pipefail
root=$PWD
git clone -q --local --no-checkout common virt-src
git -C virt-src checkout --quiet --detach "$(cat kernel/artifacts/ACK_SHA)"
cp scm-check/{qcom_scm.c,qcom_scm-smc.c,qseecom_scm.h} virt-src/drivers/firmware/qcom/
patch -d virt-src -p1 < research/graphics/0001-simpledrm-accept-android-linear-abgr8888.patch
dir=virt-src/drivers/misc/flame_vm
mkdir "$dir"
cp -r mod/{vendor,config,include,linux,qseecom,stage.c,stage.h,Makefile} "$dir/"
find "$dir" -type f ! -name '*.h' ! -name '*.c' ! -name Makefile -delete
sed -i 's/obj-m :=/obj-y :=/;s|$(src)|$(srctree)/drivers/misc/flame_vm|g' "$dir/Makefile"
cp research/qsee-build/{flame-ion.c,flame-ion.h,ion-bench.c} "$dir/"
echo 'obj-y += flame-ion.o ion-bench.o' >> "$dir/Makefile"
echo 'obj-y += flame_vm/' >> virt-src/drivers/misc/Makefile
cat >>virt-src/drivers/misc/Kconfig <<'EOF'

config FLAME_VM_ONLY
    bool
    default y
    select QCOM_SCM
    select DMA_SHARED_BUFFER
    select DMA_DECLARE_COHERENT
EOF
mkdir -p virt-out
vm() { make -s -C virt-src ARCH=arm64 LLVM=1 O="$root/virt-out" -j4 "$@"; }
vm allnoconfig
cfg=virt-out/.config
for key in CMA DMA_CMA DRM DRM_VGEM DRM_SIMPLEDRM SYNC_FILE HIGH_RES_TIMERS OF_RESERVED_MEM PRINTK TTY SERIAL_AMBA_PL011 SERIAL_AMBA_PL011_CONSOLE ARM_AMBA ARM_PSCI_FW COMPAT BINFMT_ELF BLK_DEV_INITRD RD_GZIP DEVTMPFS SYSFS PROC_FS TMPFS SHMEM MULTIUSER POSIX_TIMERS FUTEX SYSCTL KALLSYMS BUG DEBUG_KERNEL DEBUG_FS FW_LOADER DMA_SHARED_BUFFER COMMON_CLK REGULATOR INTERCONNECT QCOM_TZMEM_MODE_GENERIC; do
  virt-src/scripts/config --file "$cfg" -e "$key"
done
vm olddefconfig
cp "$cfg" evidence/virt.config
for key in CMA DMA_CMA DMA_DECLARE_COHERENT DRM_VGEM DRM_SIMPLEDRM SYNC_FILE COMPAT QCOM_SCM DMA_SHARED_BUFFER SERIAL_AMBA_PL011_CONSOLE QCOM_TZMEM_MODE_GENERIC BLK_DEV_INITRD; do
    grep -x "CONFIG_$key=y" "$cfg" || { echo "missing $key"; exit 1; }
done
if grep -Eq '^CONFIG_QCOM_(QSEECOM|TZMEM_MODE_SHMBRIDGE)=y' "$cfg"; then exit 1; fi
# Reuse only the same pinned ACK, driver inputs, toolchain, config and image.
{
    git -C virt-src rev-parse HEAD
    clang --version
    ld.lld --version
    sha256sum "$cfg" research/qsee-build/virt.sh
    git -C virt-src diff |sha256sum
    find "$dir" -type f -print0 |sort -z |xargs -0 sha256sum
    sha256sum virt-src/drivers/firmware/qcom/qseecom_scm.h
} > evidence/kernel-inputs
if cmp -s evidence/kernel-inputs virt-out/inputs && sha256sum -c virt-out/kernel.sha256; then
    echo 'Using verified cached guest Image'
else
vm drivers/misc/flame_vm/ drivers/firmware/qcom/ 2>&1 |tee evidence/virt-drivers.log
vm Image 2>&1 |tee evidence/virt-build.log
sha256sum virt-out/vmlinux virt-out/arch/arm64/boot/Image >virt-out/kernel.sha256
cp evidence/kernel-inputs virt-out/inputs
fi
llvm-nm virt-out/vmlinux > symbols
for sym in qcom_scm_qseecom_call flame_call_once qseecom_probe; do
    grep -E " [Tt] $sym$" symbols |tee -a evidence/builtin.txt
done
! grep -F '__ksymtab_qcom_scm_qseecom_call' symbols || exit 1
sha256sum virt-out/arch/arm64/boot/Image >evidence/image.sha256
mkdir -p rootfs/{dev,sys}
sudo apt-get install -y gcc-aarch64-linux-gnu g++-aarch64-linux-gnu libc6-dev-arm64-cross python3-venv ninja-build
python3 -m venv vmtools
vmtools/bin/pip install meson==1.9.2
export PATH="$PWD/vmtools/bin:$PATH"
bash research/qsee-build/gbm.sh
bash research/qsee-build/mapper.sh
vm headers
test -s virt-out/usr/include/drm/vgem_drm.h
aarch64-linux-gnu-gcc -DFLAME_ARM64_VM -Igraphics-deps/gbm -isystem virt-out/usr/include -static -Os -Wall -Werror research/qsee-build/init.c research/graphics/kms_vgem_smoke.c research/qsee-build/scanout.c mapper.o -lstdc++ graphics-deps/libminigbm.a graphics-deps/prefix/lib/libdrm.a -lpthread -lm -o rootfs/init
qemu-system-aarch64 -machine virt,gic-version=3,dumpdtb=base.dtb -cpu max -m 1600 -smp 1 -nodefaults -display none -nic none
dtc -@ -I dts -O dtb research/qsee-build/bench.dts -o bench.dtbo
fdtoverlay -i base.dtb -o test.dtb bench.dtbo
(cd rootfs; find . -print0|cpio --null -o -H newc --owner=0:0) |gzip -n > rootfs.gz
timeout 60 qemu-system-aarch64 -machine virt,gic-version=3 -cpu max -m 1600 -smp 1 -nodefaults -display none -serial stdio -no-reboot -nic none -monitor none -dtb test.dtb -kernel virt-out/arch/arm64/boot/Image -initrd rootfs.gz -append 'console=ttyAMA0 rdinit=/init panic=1' |tee evidence/boot.log
grep -F 'FLAME SCM BUILTIN DRIVER REGISTERED UNBOUND' evidence/boot.log
grep -F 'KMS_BENCH_DEVICE vgem -> simpledrm mode=1080x2280' evidence/boot.log
test "$(grep -c FLAME_MAPPER5_ROUNDTRIP evidence/boot.log)" -eq 2
test "$(grep -c MINIGBM_VGEM_LINEAR evidence/boot.log)" -eq 2
grep -F FLAME_ION_VM_PASS evidence/boot.log
grep -F KMS_BENCH_GUEST_PASS evidence/boot.log
grep -F FLAME_REJECT_BRIDGE_REQUIRED evidence/boot.log
! grep -E 'BUG:|WARNING: CPU|Kernel panic' evidence/boot.log || exit 1
