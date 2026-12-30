#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Run from a sparse platform root described in SPARSE-PLATFORM.md.
set -euo pipefail
P="$PWD"
: "${HIDL_GEN:=$P/host/bin/hidl-gen}"
: "${AIDL:=$P/host/bin/aidl}"
: "${HOST_LIBCXX:=$P/host/lib64}"
export LD_LIBRARY_PATH="$HOST_LIBCXX${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
packages=(
 android.hardware.camera.common@1.0
 android.hardware.camera.device@1.0 android.hardware.camera.device@3.2
 android.hardware.camera.device@3.3 android.hardware.camera.device@3.4 android.hardware.camera.device@3.5
 android.hardware.camera.metadata@3.2 android.hardware.camera.metadata@3.3
 android.hardware.camera.metadata@3.4 android.hardware.camera.metadata@3.5
 android.hardware.camera.provider@2.4
 android.hardware.graphics.allocator@2.0
 android.hardware.graphics.common@1.0 android.hardware.graphics.common@1.1 android.hardware.graphics.common@1.2
 android.hardware.graphics.mapper@2.0 android.hardware.graphics.mapper@2.1 android.hardware.graphics.mapper@3.0 android.hardware.graphics.mapper@4.0
 android.hidl.allocator@1.0 android.hidl.base@1.0
 android.hidl.manager@1.0 android.hidl.manager@1.1 android.hidl.manager@1.2
 android.hidl.memory@1.0 android.hidl.memory.token@1.0 android.hidl.safe_union@1.0
)
mkdir -p generated aidl_gen/{common,graphics}/{inc,src}
: >hidl-computed-hashes.txt
for pkg in "${packages[@]}"; do
  for lang in c++-headers c++-sources; do
    "$HIDL_GEN" -L"$lang" -r "android.hardware:$P/hw" -r "android.hidl:$P/src/libhidl/transport" -o "$P/generated" "$pkg"
  done
  if [[ "$pkg" == android.hardware.camera.* ]]; then
    "$HIDL_GEN" -Lhash -r "android.hardware:$P/hw" -r "android.hidl:$P/src/libhidl/transport" "$pkg" >>hidl-computed-hashes.txt
  fi
done
python3 - <<'PY'
from pathlib import Path
official={tuple(x.split('#',1)[0].split()) for x in Path('hw/current.txt').read_text().splitlines() if x.strip() and not x.startswith('#')}
built={tuple(x.split()) for x in Path('hidl-computed-hashes.txt').read_text().splitlines() if x.strip()}
assert len(built)==24 and built <= official, (len(built),built-official)
print('24/24 camera HIDL hashes match official frozen current.txt')
PY
common="$P/hw/common/aidl/aidl_api/android.hardware.common/2"
graphics="$P/hw/graphics/common/aidl/aidl_api/android.hardware.graphics.common/7"
mapfile -t common_aidl < <(find "$common" -type f -name '*.aidl' | LC_ALL=C sort)
mapfile -t graphics_aidl < <(find "$graphics" -type f -name '*.aidl' | LC_ALL=C sort)
[[ ${#common_aidl[@]} -eq 3 && ${#graphics_aidl[@]} -eq 28 ]]
aidl_hash() {
  (cd "$1"; find ./ -name '*.aidl' -print0 | LC_ALL=C sort -z | xargs -0 sha1sum; echo "$2") | sha1sum | cut -d ' ' -f1
}
[[ "$(aidl_hash "$common" 1)" == c32ddfdeb69c6e4a8a45519e6f9a39c4b66fd99f ]]
[[ "$(aidl_hash "$graphics" 6)" == 83e58c8276ecf8c32a567b3830cd4d1c0b43bfdb ]]
"$AIDL" --preprocess "$P/aidl_gen/common/preprocessed.aidl" --structured --stability vintf -I"$common" "${common_aidl[@]}"
for f in "${common_aidl[@]}"; do
  "$AIDL" --lang=ndk --structured --stability vintf --version 2 \
    --hash c32ddfdeb69c6e4a8a45519e6f9a39c4b66fd99f --min_sdk_version 29 \
    -I"$common" -h "$P/aidl_gen/common/inc" -o "$P/aidl_gen/common/src" "$f"
done
for f in "${graphics_aidl[@]}"; do
  "$AIDL" --lang=ndk --structured --stability vintf --version 7 \
    --hash 83e58c8276ecf8c32a567b3830cd4d1c0b43bfdb --min_sdk_version 29 \
    -p"$P/aidl_gen/common/preprocessed.aidl" -I"$graphics" \
    -h "$P/aidl_gen/graphics/inc" -o "$P/aidl_gen/graphics/src" "$f"
done
echo '26 HIDL packages and frozen 3+28 AIDL source files generated; do not commit generated headers.'
