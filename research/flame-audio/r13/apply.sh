#!/usr/bin/env bash
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
cd "${1:?pass the integrated R12 ACK source directory}"
sha256sum -c "$here/../r12/R12.sha256"
git apply --check --whitespace=error "$here/R12-to-R13.patch"
git apply --whitespace=error "$here/R12-to-R13.patch"
sha256sum -c "$here/R13.sha256"
