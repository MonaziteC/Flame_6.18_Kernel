#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
# Run only after image.sh in the disposable build checkout.
set -euo pipefail
root=$PWD
test -s phone-out/vmlinux.symvers
test -s phone-out/vmlinux
(cd artifacts && sha256sum -c SHA256SUMS)
cmp artifacts/Image phone-out/arch/arm64/boot/Image
cmp artifacts/flame.config phone-out/.config
mv kernel baseline-kernel
mkdir -p kernel/artifacts drivers ext/thermal/qcom
k=$root/kernel/artifacts
cp artifacts/{Image,flame.config,ACK_SHA} "$k/"
cp artifacts/engineering.dtb "$k/sm8150-google-flame.dtb"
cp artifacts/engineering.dtb artifacts/probe.dtb
while read -r setting; do
    grep -Fxq "$setting" "$k/flame.config" || echo "$setting"
done < configs/flame.config > "$k/missing-builtins.txt"
test ! -s "$k/missing-builtins.txt" || { cat "$k/missing-builtins.txt"; exit 1; }
(cd "$k"; sha256sum Image flame.config ACK_SHA sm8150-google-flame.dtb missing-builtins.txt > SHA256SUMS)
build(){ make -C phone-src ARCH=arm64 LLVM=1 'CC=ccache clang' O="$root/phone-out" -j4 "$@"; }
build modules_prepare
cp phone-out/vmlinux.symvers phone-out/Module.symvers
cp phone-src/drivers/thermal/thermal_hwmon.h ext/thermal/
cp phone-src/drivers/thermal/qcom/tsens*.[ch] ext/thermal/qcom/
cp phone-src/drivers/{i2c/busses/i2c-qcom-geni,power/supply/max1720x_battery}.c ext/
cp phone-src/drivers/{cpufreq/qcom-cpufreq-hw,input/misc/pm8941-pwrkey,rtc/rtc-pm8xxx}.c ext/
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
obj-m := boot_watch.o fts/ qcom-cpufreq-hw.o pm8941-pwrkey.o rtc-pm8xxx.o i2c-qcom-geni.o max1720x_battery.o qcom_tsens.o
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
test "$(($(ls drivers/*.ko | wc -l) + cpufreq_builtin))" -eq 8
release=$(cat phone-out/include/config/kernel.release)
echo "Checking release $release"
grep -aFq "Linux version $release " "$k/Image"
for m in drivers/*.ko; do
  echo "$m $(modinfo -F depends "$m")"
  [[ $(modinfo -F vermagic "$m") == "$release "* ]]
done
(cd drivers && sha256sum *.ko > SHA256SUMS)

export FLAME_SECURITY_BUILTIN=1
bash probe/pack.sh
bash probe/smoke.sh
! grep -E 'Unknown symbol|disagrees about version|invalid module format|Kernel panic' serial.txt || exit 1
cp probe/{Probe.ps1,LastBoot.ps1,UsbCapture.ps1} kit/
echo 'Security integration only. Not a desktop build. Device Keymaster and Titan M unverified.' > kit/BUILD-NOTES.txt
