#!/bin/bash
# Offline ACK object/DTB integration check. Use a fresh output directory.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
src=$(realpath "${1:?ACK source}")
base=$(realpath "${2:?baseline .config}")
dest=$(realpath -m "${3:?fresh scratch directory}")
mkdir "$dest"
mkdir "$dest/out"
# Private shadow source tree. Unlink changed symlinks before writing.
cp -as "$src" "$dest/linux"
cd "$dest/linux"
dir=drivers/pci/controller/dwc
q=arch/arm64/boot/dts/qcom/sm8150-google-flame.dts
for f in "$dir/pcie-qcom.c" "$dir/Makefile" "$q"; do
    test -L "$f"
    unlink "$f"
    cp "$src/$f" "$f"
done
patch -p1 --fuzz=0 < "$here/0001-floral-host.patch"
for f in cold.h pon-guard.h flame-cold.h sequence.h flame_ab.h flame_ab.c endpoint.inc identify.inc engine.inc irq.h span.h wire.h remote.inc sync.inc; do
    test ! -e "$dir/$f"
    cp "$here/$f" "$dir/"
done
printf '\nobj-y += flame_ab.o\n' >>"$dir/Makefile"
printf '\n' >>"$q"
cat "$here/flame-ab.dtsi" >>"$q"
cp "$base" "$dest/out/.config"
scripts/config --file "$dest/out/.config" -e I2C_QCOM_GENI
build=(make -s O="$dest/out" ARCH=arm64 LLVM=1 -j4)
"${build[@]}" olddefconfig
for opt in I2C_QCOM_GENI PCI_MSI PCIE_QCOM PHY_QCOM_QMP_PCIE QCOM_GENI_SE; do
    grep -qx "CONFIG_${opt}=y" "$dest/out/.config"
done
"${build[@]}" "$dir/pcie-qcom.o" "$dir/flame_ab.o" drivers/i2c/busses/i2c-qcom-geni.o qcom/sm8150-google-flame.dtb
cd "$dest/out"
ld.lld -r "$dir/pcie-qcom.o" "$dir/flame_ab.o" drivers/i2c/busses/i2c-qcom-geni.o -o abc-integration.o
llvm-nm abc-integration.o >abc-symbols
for fn in identify_store pmic_result_show ab_endpoint_probe abc_prepare flame_ab_irq flame_ab_prepare_sync flame_ab_remote_alloc geni_i2c_probe; do
    grep -w "$fn" abc-symbols
done
bash "$here/check-dtb-negative.sh" arch/arm64/boot/dts/qcom/sm8150-google-flame.dtb
