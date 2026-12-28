#!/bin/sh
set -eu
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
ACK=$(realpath "$1")
for t in test-provider.py test-lifecycle.py test-stage5.py test-core.py test-adm.py test-adm-request.py test-usb.py; do python3 "$here/$t" "$ACK"; done
sh "$here/metadata/run.sh" "$ACK"
