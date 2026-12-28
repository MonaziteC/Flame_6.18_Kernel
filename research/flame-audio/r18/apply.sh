#!/bin/sh
set -eu
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
ACK=$(realpath "$1")
cd "$ACK"
sha256sum -c "$here/R17-base.sha256"
git apply --check "$here/R17-to-R18.patch"
git apply "$here/R17-to-R18.patch"
sha256sum -c "$here/R18.sha256"
