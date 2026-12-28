#!/usr/bin/env bash
set -euo pipefail
d="$(cd "$(dirname "$0")" && pwd)"
src="${1:?path to integrated final R15 source}"
cd "$src"
sha256sum -c "$d/../r15/R15-final.sha256"
git apply --check --whitespace=error "$d/R15-AOD-final.patch"
git apply --whitespace=error "$d/R15-AOD-final.patch"
sha256sum -c "$d/R15-AOD-final.sha256"
