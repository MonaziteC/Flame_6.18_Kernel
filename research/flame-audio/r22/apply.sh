#!/bin/sh
# Apply R22d unified patch on an integrated R21-CalFix ACK source tree.
set -eu
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
ack=$(realpath "${1:?pass exact R21-CalFix integrated ACK source tree}")
cd "$ack"
sha256sum -c "$here/R21-calfix-base.sha256"
(cd "$here"; printf '%s  %s\n' 5a76d5151b9e72df0be5b0c1bd5ef04a2c9d59a91670e6ad350de7268145c3a1 r21-calfix-to-r22d.patch | sha256sum -c -)
git apply --check "$here/r21-calfix-to-r22d.patch"
git apply "$here/r21-calfix-to-r22d.patch"
sha256sum -c "$here/R22d.sha256"
