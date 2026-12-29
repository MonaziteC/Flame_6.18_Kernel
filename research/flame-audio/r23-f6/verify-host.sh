#!/usr/bin/env bash
# Host-only production-function tests. No device or DSP operations.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
hal="$(realpath "${1:?exact replayed F6 native CAF source}")"
boot="$(realpath "${2:?exact replayed F6 boot verifier source}")"
tmp="$(mktemp -d)"; trap 'rm -rf -- "$tmp"' EXIT
python3 "$here/tests/test-f5-regression.py" "$hal"
python3 "$here/tests/test-f6.py" "$hal"
python3 "$here/tests/test-observe.py" "$hal"
cc -std=gnu11 -O2 -I"$boot" "$here/tests/full-cold-observer.c" -o "$tmp/cold"
mkdir "$tmp/empty"
(cd "$tmp"; ./cold)
