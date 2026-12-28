#!/usr/bin/env bash
set -euo pipefail
HERE=$(cd -- "$(dirname -- "$0")" && pwd)
PIN=3ac0f60c063abd720724c6ee2734eed8c0910faa
[[ $# == 1 ]] || { echo 'usage: apply-source.sh CLEAN_CAF_CHECKOUT' >&2; exit 2; }
SRC=$(cd -- "$1" && pwd)
[[ $(git -C "$SRC" rev-parse HEAD) == "$PIN" ]] || { echo 'wrong exact public CAF revision' >&2; exit 1; }
[[ -z $(git -C "$SRC" status --porcelain --untracked-files=all) ]] || { echo 'use a clean independent checkout' >&2; exit 1; }
cd "$SRC"
git apply --check "$HERE/0001-native-r3.patch"
git apply "$HERE/0001-native-r3.patch"
git apply --check "$HERE/0002-r17-native-audio.patch"
git apply "$HERE/0002-r17-native-audio.patch"
sha256sum -c "$HERE/native-source.sha256"
