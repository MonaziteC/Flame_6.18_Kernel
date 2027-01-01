#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
scratch=$(mktemp -d)
trap 'rm -rf "$scratch"' EXIT
for test in test cold_test data_test mmio_test sync_test; do
    cc -Wall -Wextra -Wno-unused-parameter -Werror -fsanitize=address,undefined \
        -no-pie "$test.c" -o "$scratch/$test"
    ASAN_OPTIONS=detect_leaks=0 UBSAN_OPTIONS=halt_on_error=1 "$scratch/$test"
done
bash identity-test.sh

bash perst-test.sh
