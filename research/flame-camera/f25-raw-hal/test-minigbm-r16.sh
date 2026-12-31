#!/bin/bash
# Actual pinned MSM backend and exact extracted drv_get_combination, no ioctl.
set -euo pipefail
: "${MINIGBM:?patched minigbm source}" "${LIBDRM:?official libdrm source}" "${OUT:?new fixture output dir}"
test ! -e "$OUT";mkdir "$OUT";D=$(cd "$(dirname "$0")" && pwd)
python3 - "$MINIGBM" "$OUT" <<'PY'
from pathlib import Path
import sys
s=(Path(sys.argv[1])/'drv.c').read_text();a=s.index('struct combination *drv_get_combination(');b=s.index('\nstruct bo *drv_bo_new(',a);c=s.index('void drv_log_prefix(');d=s.index('\nint drv_resource_info(',c);(Path(sys.argv[2])/'drv_get_combination.inc').write_text('#include <stdarg.h>\n'+s[a:b]+'\n'+s[c:d]+'\n')
PY
cc -D_GNU_SOURCE=1 -ffunction-sections -fdata-sections -fsanitize=address,undefined -O1 -g -Wall -Wextra -Wno-unused-parameter -I"$OUT" -I"$MINIGBM" -I"$LIBDRM" -I"$LIBDRM/include/drm" "$D/test_minigbm_r16.c" "$MINIGBM/drv_helpers.c" "$MINIGBM/drv_array_helpers.c" -Wl,--gc-sections -Wl,-l:libdrm.so.2 -ldl -pthread -o "$OUT/test_minigbm_r16"
ASAN_OPTIONS=detect_leaks=0 "$OUT/test_minigbm_r16"
