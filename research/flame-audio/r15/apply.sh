#!/usr/bin/env bash
set -euo pipefail
d="$(cd "$(dirname "$0")" && pwd)"
src="${1:?path to integrated ACK R14 final source}"
cd "$src"
sha256sum -c "$d/../r14/R14-final.sha256"
git apply --check --whitespace=error "$d/R14-to-R15.patch"
git apply --whitespace=error "$d/R14-to-R15.patch"
sha256sum -c "$d/R15.sha256"
git apply --check --whitespace=error "$d/R15-metadata-final.patch"
git apply --whitespace=error "$d/R15-metadata-final.patch"
sha256sum -c "$d/R15-final.sha256"
