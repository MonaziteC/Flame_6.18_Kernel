#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
# Run outside the production image pipeline. Never writes to the input tree.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
root=$(cd "$here/../.." && pwd)
ack=$(realpath "${1:?ACK source required}")
config=${2:?merged .config required}
base=${3:-$root/dts/sm8150-google-flame.dts}
out=${4:-$root/out/usb-lab}
q=$ack/arch/arm64/boot/dts/qcom
# Do not pair these trees with the legacy mode callback or USB2-only worker.
for patch in ss-session qmp-dp; do
    git -C "$ack" apply --reverse --check "$here/$patch.patch" || {
        echo "Missing $patch changes in $ack" >&2
        exit 1
    }
done
mkdir -p "$out"
while read -r setting; do
    grep -qxF "$setting" "$config" || { echo "Need $setting" >&2; exit 1; }
done < "$here/usb.config"
build() {
    local name=$1 number=$2
    {
        cat "$base"
        echo
        if [[ $number == 1 ]] && ! grep -q 'google,flame-vbus-status' "$base"; then
            cat "$here/usbin.dtsi"
        fi
        if [[ $number != 0 ]]; then cat "$here/profile.dtsi"; fi
    } | cpp -nostdinc -undef -D__DTS__ -DFLAME_PROFILE="$number" -x assembler-with-cpp \
        -I"$(dirname "$base")" -I"$ack/include" -I"$ack/include/uapi" -I"$q" - > "$out/$name.pp"
    dtc -@ -Egraph_endpoint -Egraph_port -I dts -O dtb -o "$out/$name.dtb" "$out/$name.pp" \
        2>"$out/$name.log" || { cat "$out/$name.log" >&2; return 1; }
    if [[ $number != 0 ]]; then python3 "$here/verify.py" "$out/$name.dtb" "$name"; fi
    if [[ $number -lt 2 ]]; then bash "$root/scripts/check-dtb.sh" "$out/$name.dtb"; fi
}
build baseline 0
build ss 1
build dock 2
build dp 3
sha256sum "$base" "$config" "$out"/{baseline,ss,dock,dp}.dtb > "$out/inputs-and-dtbs.sha256"
