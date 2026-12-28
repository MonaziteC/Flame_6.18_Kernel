#!/bin/sh
set -eu
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
ACK=$(realpath "$1")
cd "$ACK"
sha256sum -c "$here/R16-R17-base.sha256"
git apply --check "$here/R16-to-R17.patch"
git apply "$here/R16-to-R17.patch"
sha256sum -c "$here/R17.sha256"
