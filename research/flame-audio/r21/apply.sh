#!/bin/sh
# Apply on a separate ACK tree that already contains the published R20 source.
set -eu
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
ack=$(realpath "${1:?pass exact R20 integrated ACK source tree}")
cd "$ack"
sha256sum -c "$here/R20-base.sha256"
(cd "$here"; printf '%s  %s\n' 2b2630aa9c18dac0b42655cf36e84ef00d0dfff38b01ee9dfaa29bfb623aae7a R20-to-R21.patch | sha256sum -c -)
git apply --check "$here/R20-to-R21.patch"
git apply "$here/R20-to-R21.patch"
sha256sum -c "$here/R21.sha256"
