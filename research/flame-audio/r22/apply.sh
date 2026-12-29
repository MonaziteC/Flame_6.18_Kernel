#!/bin/sh
# Apply R22f unified patch on an integrated R21-CalFix ACK source tree.
set -eu
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
ack=$(realpath "${1:?pass exact R21-CalFix integrated ACK source tree}")
cd "$ack"
sha256sum -c "$here/R21-calfix-base.sha256"
(cd "$here"; printf '%s  %s\n' 9a868f4367fe72b797d22bb8a274cdaa63f92fbe47d035adbc93a9a929022996 r21-calfix-to-r22f.patch | sha256sum -c -)
git apply --check "$here/r21-calfix-to-r22f.patch"
git apply "$here/r21-calfix-to-r22f.patch"
sha256sum -c "$here/R22f.sha256"
