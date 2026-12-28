#!/bin/sh
set -eu
h=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
ack=$(realpath "${1:?pass the integrated R21 ACK directory}")
hal=$(realpath "${2:?pass the integrated R21 HAL directory containing flame_native_contract.h}")
Q="$ack/sound/soc/qcom/qdsp6"
python3 "$h/test-physical.py" "$ack/sound/soc/codecs/cs35l36.c"
python3 "$h/test-owner.py" "$Q"
python3 "$h/test-live-set.py" "$Q/flame-audio-owner.c"
python3 "$h/test-mm1-q31.py" "$Q/q6asm.c" "$hal/flame_native_contract.h" "$Q/q6asm-dai.c"
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT INT TERM
cc -std=gnu11 -Wall -Werror -Wno-sign-compare -I"$h/mock" -I"$Q" "$h/volume-ingress-test.c" "$Q/flame-audio-cal-uapi.c" "$Q/flame-cal-metadata.c" -o "$T/volume"
"$T/volume"
