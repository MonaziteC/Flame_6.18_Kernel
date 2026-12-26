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
git -C common apply "$root/research/graphics/0001-simpledrm-accept-android-linear-abgr8888.patch"
mkdir -p out artifacts ext/{dma/qcom,thermal/qcom} drivers
cat probe/citadel.dtsi >> dts/sm8150-google-flame.dts
bash scripts/board.sh
cp probe/citadel{.h,-spi.c} ext/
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
# GPI portion of upstream 5ac5ec84734f. This ACK uses manual CS in FIFO mode.
patch --batch --fuzz=0 --forward -d ext -p1 < probe/geni-gpi-cs.patch
python3 probe/test-geni-gpi-cs.py ext/spi-geni-qcom.c ext/dma/qcom/gpi.c \
    common/include/linux/dma/qcom-gpi-dma.h common/include/linux/bitfield.h
cp common/drivers/{cpufreq/qcom-cpufreq-hw,input/misc/pm8941-pwrkey,rtc/rtc-pm8xxx}.c ext/
curl -fsSL --retry 3 'https://gitlab.nura.eco/soc/qualcomm-sm8150/linux/-/archive/v7.0.0-sm8150/linux-v7.0.0-sm8150.tar.gz?path=drivers/input/touchscreen/fts_touch' -o ft.tar.gz
echo '646a48855cae9ff6c4e643e308ddc277f929a5f2e7a38b7b2211962114c033ab  ft.tar.gz' | sha256sum -c -
mkdir ext/fts
tar xzf ft.tar.gz --strip-components=5 -C ext/fts
python3 - <<'PY'
from pathlib import Path
def body(file,signature,replacement):
    p=Path(file)
    s=p.read_text()
    start=s.index('{',s.index(signature))
    end=s.index('\n}',start)
    p.write_text(s[:start]+'{\n'+replacement+s[end:])
body('ext/fts/fts.c','static int fts_fw_update(struct fts_ts_info *info)\n{','    return fts_init_sensing(info);')
for fn in ['flashProcedure','flash_burn']:
    body('ext/fts/fts_lib/ftsFlash.c','int '+fn+'(', '    return -EPERM;')
PY
sed -i 's/^obj-$(CONFIG_TOUCHSCREEN_STM_FTS_DOWNSTREAM)/obj-m/' ext/fts/Makefile
printf '\nccflags-y += -DCONFIG_TOUCHSCREEN_STM_FTS_DOWNSTREAM_SPI=1 -Wno-error\n' >> ext/fts/Makefile
cp probe/boot_watch.c ext/
cat > ext/Makefile <<'EOF'
obj-m := citadel-spi.o boot_watch.o fts/ qcom-cpufreq-hw.o pm8941-pwrkey.o rtc-pm8xxx.o dma/qcom/gpi.o spi-geni-qcom.o i2c-qcom-geni.o max1720x_battery.o qcom_tsens.o
qcom_tsens-y := thermal/qcom/tsens.o thermal/qcom/tsens-v2.o thermal/qcom/tsens-v1.o thermal/qcom/tsens-v0_1.o thermal/qcom/tsens-8960.o
EOF
# Do not build or package a duplicate driver when CPUFreq is built in.
cpufreq_builtin=0
if grep -Fxq CONFIG_ARM_QCOM_CPUFREQ_HW=y "$k/flame.config"; then
    cpufreq_builtin=1
    sed -i 's/ qcom-cpufreq-hw\.o / /' ext/Makefile
fi
build M="$root/ext" modules
find ext -name '*.ko' -exec cp {} drivers/ \;
test "$(($(ls drivers/*.ko | wc -l) + cpufreq_builtin))" -eq 11
release=$(cat out/include/config/kernel.release)
echo "Checking release $release"
grep -aFq "Linux version $release " "$k/Image"
for m in drivers/*.ko; do
  echo "$m $(modinfo -F depends "$m")"
  [[ $(modinfo -F vermagic "$m") == "$release "* ]]
done
(cd drivers && sha256sum *.ko > SHA256SUMS)
