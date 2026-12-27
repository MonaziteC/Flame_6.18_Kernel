#!/usr/bin/env bash
# Run from repository root after Image and modules have finished.
set -euo pipefail
out=${1:-out}
dest=${2:-artifacts}
grep -Fxq CONFIG_VIDEO_QCOM_VENUS=m "$out/.config"
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
mkdir -p "$dest"
declare -A paths done
while IFS= read -r obj; do
  if [[ $obj = *.o ]]; then obj=${obj%.o}.ko; fi
  base=${obj##*/}
  base=${base%.ko}
  paths[${base//-/_}]="$out/$obj"
done < "$out/modules.order"

collect() {
  local key=${1//-/_} file dep deps
  local -a list
  [[ -z ${done[$key]:-} ]] || return 0
  file=${paths[$key]:?missing module in modules.order}
  test -s "$file"
  done[$key]=1
  deps=$(llvm-readelf -p .modinfo "$file" | sed -n 's/^.*] *\(depends=.*\)$/\1/p')
  [[ $deps == depends=* ]] || { echo "missing .modinfo dependencies in $file" >&2; exit 1; }
  deps=${deps#depends=}
  IFS=, read -r -a list <<< "$deps"
  for dep in "${list[@]}"; do
    collect "$dep"
  done
  cp "$file" "$tmp/"
  printf '%s\n' "${file##*/}" >> "$tmp/$order"
}
order=core.list
collect venus_core
order=decoder.list
collect venus_dec
cp scripts/venus-manual.sh "$tmp/"
cp "$out/include/config/kernel.release" "$tmp/"
(cd "$tmp" && sha256sum *.ko *.list kernel.release > SHA256SUMS)
tar -C "$tmp" -czf "$dest/venus-manual.tar.gz" .
