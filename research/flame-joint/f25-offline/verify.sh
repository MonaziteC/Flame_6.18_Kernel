#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/../.."
bash flame-airbrush/f25-recovery/check-host.sh
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
cp -r flame-venus/f25-r12-c2-first-au "$tmp/test"
python3 - "$tmp" flame-venus/f25-codec2-mmap/0001*.patch <<'PY'
from pathlib import Path
import sys,re
for part in re.split(r'^diff --git ',Path(sys.argv[2]).read_text(),flags=re.M):
    match=re.search(r'^\+\+\+ b/(common/include/v4l2_codec2/common/Flame\w+.h)$',part,re.M)
    if match:
        out=Path(sys.argv[1])/'base'/match[1]
        out.parent.mkdir(parents=True,exist_ok=True)
        out.write_text(''.join(s[1:] for s in part.splitlines(True) if s.startswith('+') and not s.startswith('+++')))
PY
patch --fuzz=0 -d "$tmp/test" -p1 <flame-venus/f25-paced-avc/0001-paced-split.patch
python3 flame-venus/f25-r12-joint-host/test_sleep_model.py
cd "$tmp/test"
python3 harness/gen_fixture.py
sed -i 's/-O1 -g/-O0 -g0/' run-host-portable.sh
FLAME_C2_BASE_ROOT="$tmp/base" bash run-host-portable.sh
