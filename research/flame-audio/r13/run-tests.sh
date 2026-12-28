#!/usr/bin/env bash
set -euo pipefail
test "$#" = 1 || test "$#" = 2 || { echo "Usage: $0 <R13 ACK tree> [authorized original Global_cal.acdb]" >&2; exit 2; }
base=$(cd -- "$(dirname -- "$0")" && pwd)
ack=$(cd -- "$1" && pwd)
(cd "$ack"; sha256sum --check "$base/R13.sha256")
python3 -B "$base/tests/test_r13_media.py" "$ack"
python3 -B "$base/tests/test_afe_custom.py" "$ack"
python3 -B "$base/tests/test_provider.py" "$ack"
python3 -B "$base/tests/test_lifecycle.py" "$ack"
python3 -B "$base/tests/test_battery_status.py" "$ack/drivers/power/supply/max1720x_battery.c"
python3 -B "$base/tests/test_owner.py" "$ack/sound/soc/qcom/qdsp6/q6core.c"
python3 -B "$base/tests/test_peer_ack.py" "$ack/sound/soc/qcom/qdsp6/q6core.c"
python3 -B "$base/tests/test_ready_combined.py" "$ack"
(cd "$base"; python3 -B test_diagnostics.py)
if [ "$#" = 2 ]; then
  temp=$(mktemp -d); trap 'rm -rf -- "$temp"' EXIT
  src="$ack/sound/soc/qcom/qdsp6"
  cc -std=gnu11 -Wall -Werror -fsanitize=undefined -fno-sanitize-recover=all \
    -I"$base/tests/topology-mock" -I"$src" "$base/tests/test_selector.c" \
    "$src/flame-global-topology.c" -lcrypto -o "$temp/selector"
  "$temp/selector" < "$2"
  python3 -B "$base/tests/test_avcs_wire.py" "$ack" "$2"
else
  echo 'SKIP authorized original factory asset tests (no asset supplied; verified separately on exact original bytes).'
fi
