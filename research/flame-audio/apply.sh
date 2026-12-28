#!/usr/bin/env bash
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
cd "${1:?pass prepared phone-src path}"
sha256sum -c "$here/base.sha256"
git apply --check --whitespace=error "$here/audio.patch"
git apply --whitespace=error "$here/audio.patch"
sha256sum -c "$here/final.sha256"
