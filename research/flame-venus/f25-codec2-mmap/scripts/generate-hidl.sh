#!/bin/bash
# SPDX-License-Identifier: BSD-3-Clause
# Input: official android-17.0.0_r1 hidl-gen, hardware/interfaces tree,
# system/libhidl/transport tree, new generated output directory. Configure
# LD_LIBRARY_PATH for same exact host libstdc++/libc++ tool dependency.
set -euo pipefail
H=$(realpath "$1"); HW=$(realpath "$2"); T=$(realpath "$3"); D=$(realpath -m "$4")
[[ ! -e "$D" ]]; mkdir -p "$D"
echo "9a3101a5a1c5db874ad661573cb60b324cea328954a10c9c750dcf3b6bd96863  $H" | sha256sum -c
for pkg in android.hidl.base@1.0 android.hidl.safe_union@1.0 android.hidl.manager@1.0 android.hidl.manager@1.1 android.hidl.manager@1.2 android.hidl.memory@1.0 android.hidl.memory.token@1.0 android.hidl.allocator@1.0 android.hardware.graphics.common@1.0 android.hardware.graphics.common@1.1 android.hardware.graphics.common@1.2 android.hardware.graphics.bufferqueue@1.0 android.hardware.graphics.bufferqueue@2.0 android.hardware.graphics.mapper@2.0 android.hardware.graphics.mapper@2.1 android.hardware.graphics.mapper@3.0 android.hardware.graphics.mapper@4.0 android.hardware.media@1.0 android.hardware.media.bufferpool@2.0 android.hardware.media.omx@1.0 android.hardware.media.c2@1.0; do
 "$H" -Lc++-headers -r "android.hardware:$HW" -r "android.hidl:$T" -o "$D" "$pkg"
done
"$H" -Lhash -r "android.hardware:$HW" -r "android.hidl:$T" android.hardware.media.c2@1.0 > "$D/c2-hashes.txt"
python3 - "$HW/current.txt" "$D/c2-hashes.txt" <<'PY'
import pathlib,sys
O={tuple(x.split('#',1)[0].split()) for x in pathlib.Path(sys.argv[1]).read_text().splitlines() if x.strip() and not x.startswith('#')}
B={tuple(x.split()) for x in pathlib.Path(sys.argv[2]).read_text().splitlines() if x.strip()}
assert len(B)==9 and B<=O,(len(B),B-O)
print('9/9 actual frozen C2 HIDL hashes verified')
PY
