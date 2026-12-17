#!/usr/bin/env bash
set -euo pipefail
q=common/arch/arm64/boot/dts/qcom
name=sm8150-google-flame
cp "dts/$name.dts" "$q/"
grep -Fq "$name.dtb" "$q/Makefile" || printf '\ndtb-$(CONFIG_ARCH_QCOM) += %s.dtb\n' "$name" >> "$q/Makefile"
cpp -nostdinc -Icommon/include -Icommon/include/uapi -I"$q" -undef -D__DTS__ -x assembler-with-cpp "$q/$name.dts" > out/flame.pp
dtc -I dts -O dtb -o artifacts/probe.dtb out/flame.pp 2>artifacts/dtc.log || { cat artifacts/dtc.log; exit 1; }
bash scripts/check-dtb.sh artifacts/probe.dtb
