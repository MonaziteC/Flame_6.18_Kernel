#!/usr/bin/env bash
set -euo pipefail
d="$(cd "$(dirname "$0")" && pwd)"
src="${1:?path to integrated ACK R13 source}"
cd "$src"
sha256sum -c "$d/../r13/R13.sha256"
git apply --check --whitespace=error "$d/R13-to-R14.patch"
git apply --whitespace=error "$d/R13-to-R14.patch"
sha256sum -c "$d/R14.sha256"
git apply --check --whitespace=error "$d/R14-critical-final.patch"
git apply --whitespace=error "$d/R14-critical-final.patch"
sha256sum -c "$d/R14-final.sha256"
