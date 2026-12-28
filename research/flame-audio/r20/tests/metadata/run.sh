#!/bin/sh
# Host-only codec metadata/encoder tests of real source tree (no transport).
set -eu
here=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)
src=${1:?Usage: ./run.sh ACK-source-root}
p=$src/sound/soc/qcom/qdsp6
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT INT TERM
"${CC:-cc}" -std=gnu11 -Wall -Wextra -Werror -Wno-sign-compare -Wno-unused-parameter -fsanitize=undefined -fno-sanitize-recover=all -I"$here/mock" -I"$p" "$here/test-topology-rate.c" "$p/flame-cal-metadata.c" "$p/flame-audio-cal-uapi.c" "$p/flame-afe-topology.c" -o "$tmp/test"
"$tmp/test"
