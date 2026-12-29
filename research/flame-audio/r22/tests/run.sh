#!/bin/sh
set -eu
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
ack=$(realpath "${1:?pass integrated R22f ACK source tree}")
python3 "$here/test-r22-audio-fixes.py" "$ack"
python3 "$here/test-flame-vi-report.py" "$ack"
python3 "$here/test-q6core-legacy-isolation.py" "$ack"
python3 "$here/test-q6adm-callback.py" "$ack"
python3 "$here/../../r19/tests/test-oem-afe-asm.py" "$ack"
