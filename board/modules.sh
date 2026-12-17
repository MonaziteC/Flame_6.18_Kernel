#!/usr/bin/env bash
set -euo pipefail
root=$PWD
k=$root/kernel/artifacts
(cd "$k"; sha256sum -c SHA256SUMS)
rev=$(cat "$k/ACK_SHA")
test "$rev" = 3dd93d5f1d922d5aa97103f2322c46b724c62e17
git init -q common
git -C common fetch --depth=1 https://android.googlesource.com/kernel/common "$rev"
git -C common checkout --detach FETCH_HEAD
mkdir -p out artifacts ext/{dma/qcom,thermal/qcom} drivers
bash scripts/board.sh
cp "$k/flame.config" out/.config
build() { make -C common ARCH=arm64 LLVM=1 O="$root/out" -j4 "$@"; }
build olddefconfig
diff -u "$k/flame.config" out/.config
build modules_prepare
cp "$k/Module.symvers" out/
cp common/drivers/dma/{dmaengine,virt-dma}.h ext/dma/
cp common/drivers/dma/qcom/gpi.c ext/dma/qcom/
cp common/drivers/thermal/thermal_hwmon.h ext/thermal/
cp common/drivers/thermal/qcom/tsens*.[ch] ext/thermal/qcom/
cp common/drivers/{i2c/busses/i2c-qcom-geni,spi/spi-geni-qcom,power/supply/max1720x_battery}.c ext/
cat > ext/Makefile <<'EOF'
obj-m := dma/qcom/gpi.o spi-geni-qcom.o i2c-qcom-geni.o max1720x_battery.o qcom_tsens.o
qcom_tsens-y := thermal/qcom/tsens.o thermal/qcom/tsens-v2.o thermal/qcom/tsens-v1.o thermal/qcom/tsens-v0_1.o thermal/qcom/tsens-8960.o
EOF
build M="$root/ext" modules
find ext -name '*.ko' -exec cp {} drivers/ \;
test "$(ls drivers/*.ko | wc -l)" -eq 5
release=$(cat out/include/config/kernel.release)
echo "Checking release $release"
grep -aFq "Linux version $release " "$k/Image"
for m in drivers/*.ko; do
  echo "$m $(modinfo -F depends "$m")"
  [[ $(modinfo -F vermagic "$m") == "$release "* ]]
done
(cd drivers && sha256sum *.ko > SHA256SUMS)
