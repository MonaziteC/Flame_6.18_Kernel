#!/usr/bin/env bash
# Apply only after the exact R10 and R11 replay. No default CI hook.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
cd "${1:?pass the R11-integrated ACK source directory}"
sha256sum -c "$here/../r11/R11.sha256"
git apply --check --whitespace=error "$here/R11-to-R12.patch"
git apply --whitespace=error "$here/R11-to-R12.patch"
sha256sum -c "$here/R12.sha256"
