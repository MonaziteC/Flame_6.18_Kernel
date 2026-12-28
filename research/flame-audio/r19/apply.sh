#!/bin/sh
set -eu
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
ACK=$(realpath "$1")
cd "$ACK"
sha256sum -c "$here/R18-base.sha256"
git apply --check "$here/R18-to-R19.patch"
git apply "$here/R18-to-R19.patch"
sha256sum -c "$here/R19.sha256"
