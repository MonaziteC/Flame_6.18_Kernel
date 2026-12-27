#!/usr/bin/env bash
# Derive a single-variable control DTB from the exact failed RAM kit.
set -euo pipefail
if (( $# != 2 )); then
  echo "usage: bash $0 original.dtb new-control.dtb" >&2
  exit 2
fi
src=$1
dst=$2
node=/soc@0/video-codec@aa00000
[[ -s "$src" && ! -e "$dst" && ! -L "$dst" ]]
[[ $(fdtget "$src" / model) == 'Google Pixel 4' ]]
[[ $(fdtget -tx "$src" / qcom,msm-id | awk '{print $2}') == 20000 ]]
[[ $(fdtget "$src" "$node" compatible) == qcom,sm8150-venus ]]
[[ $(fdtget "$src" "$node" status) == okay ]]
[[ $(fdtget -tx "$src" "$node" reg) == '0 aa00000 0 100000' ]]
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
cp "$src" "$tmp/control.dtb"
fdtput -t s "$tmp/control.dtb" "$node" status disabled
[[ $(fdtget "$tmp/control.dtb" "$node" status) == disabled ]]
# Compare complete decompiled trees after changing back just that property.
cp "$tmp/control.dtb" "$tmp/restored.dtb"
fdtput -t s "$tmp/restored.dtb" "$node" status okay
for input in "$src" "$tmp/restored.dtb" "$tmp/control.dtb"; do
  dtc -q -q -I dtb -O dts -s "$input" > "$tmp/tree"
  if [[ "$input" == "$src" ]]; then
    cp "$tmp/tree" "$tmp/original"
  elif [[ "$input" == "$tmp/restored.dtb" ]]; then
    cmp "$tmp/original" "$tmp/tree"
  else
    diff -U3 "$tmp/original" "$tmp/tree" || [[ $? == 1 ]]
  fi
done
(set -o noclobber; cat "$tmp/control.dtb" > "$dst")
sha256sum "$src" "$dst"
