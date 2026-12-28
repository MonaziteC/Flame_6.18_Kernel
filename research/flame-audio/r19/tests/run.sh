#!/bin/sh
set -eu
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
ACK=$(realpath "$1")
for t in test-core.py test-adm.py test-oem-afe-asm.py test-standby.py test-machine.py; do python3 "$here/$t" "$ACK"; done
