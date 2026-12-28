#!/bin/sh
set -eu
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
ACK=$(realpath "$1")
tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
cc -std=gnu11 -Wall -Wextra -Werror -Wno-unused-parameter -fsanitize=undefined -fno-sanitize-recover=all \
 -I"$here/mock" -I"$ACK/sound/soc/qcom/qdsp6" "$here/test-mvm.c" -o "$tmp/test-mvm"
"$tmp/test-mvm"
python3 "$here/test-cvd-card.py" "$ACK"
python3 "$here/test-socinfo.py" "$ACK"
python3 "$here/test-core-ready.py" "$ACK"
