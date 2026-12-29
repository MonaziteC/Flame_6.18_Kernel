#!/usr/bin/env bash
# Synthetic checks of actual frozen source functions, NOT phone/physical output.
set -euo pipefail
here=$(cd -- "$(dirname -- "$0")" && pwd)
[[ $# == 2 ]] || { echo 'Usage: verify-host.sh INTEGRATED_ACK_TREE INTEGRATED_NATIVE_CAF_TREE' >&2; exit 2; }
k=$(realpath "$1"); h=$(realpath "$2"); tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
python3 "$here/tests/test-clean-standby.py" "$k"
python3 "$here/tests/test-observer.py" "$k"
python3 "$here/tests/test-period-wait.py" "$k/sound/soc/qcom/qdsp6/q6asm-dai.c"
python3 "$here/../r19/tests/test-oem-afe-asm.py" "$k"
python3 "$here/../r22/tests/test-q6adm-callback.py" "$k"
cc -std=c11 -Wall -fsanitize=undefined -I"$h/hal" -I"$here/tests/include" "$here/tests/test-submit.c" -o "$tmp/test-submit"
"$tmp/test-submit"
