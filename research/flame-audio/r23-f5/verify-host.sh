#!/bin/sh
set -eu
: "${1:?F4 CAF}" "${2:?replayed F5 CAF}" "${3:?replayed F5 boot source}"
here=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)
old=$(realpath "$1"); new=$(realpath "$2"); boot=$(realpath "$3")
t=$(mktemp -d); trap 'rm -rf -- "$t"' EXIT HUP INT TERM
ln -s "$boot" "$t/after"
cp "$here"/tests/test-*.c "$t/"
for x in test-cycle test-io test-persist test-card-ready; do
 cc -std=gnu11 -Wall -Wextra -O2 -I "$boot" "$t/$x.c" -o "$t/$x"
done
# Synthetic fixture; tests never access real remoteproc or Android devices.
for pair in '0:slpi' '1:modem' '2:cdsp' '3:adsp'; do
 i=${pair%:*}; n=${pair#*:}; mkdir -p "$t/fixture/remoteproc$i"; printf '%s\n' "$n" >"$t/fixture/remoteproc$i/name"; printf 'running\n' >"$t/fixture/remoteproc$i/state"
done
"$t/test-cycle"; "$t/test-io"; "$t/test-persist" "$t/fixture"; "$t/test-card-ready"
python3 "$here/tests/test-f5.py" "$old" "$new"
