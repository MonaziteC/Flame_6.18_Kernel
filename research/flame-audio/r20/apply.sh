#!/bin/sh
set -eu
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
ACK=$(realpath "$1")
cd "$ACK"
sha256sum -c "$here/R19-base.sha256"
git apply --check "$here/R19-to-R20.patch"
git apply "$here/R19-to-R20.patch"
sha256sum -c "$here/R20.sha256"
