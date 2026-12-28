#!/usr/bin/env bash
set -euo pipefail
d="$(cd "$(dirname "$0")" && pwd)"
src="${1:?path to integrated final R15+AOD ACK source}"
cd "$src"
sha256sum -c "$d/../r15-aod/R15-AOD-final.sha256"
git apply --check --whitespace=error "$d/R15-to-R16.patch"
git apply --whitespace=error "$d/R15-to-R16.patch"
sha256sum -c "$d/R16.sha256"
