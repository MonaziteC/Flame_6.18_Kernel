#!/usr/bin/env bash
set -euo pipefail
test "$#" = 1 || { echo "usage: $0 <integrated-R12-ACK-source>" >&2; exit 2; }
src=$(realpath "$1"); here=$(cd "$(dirname "$0")" && pwd)
q6="$src/sound/soc/qcom/qdsp6/q6core.c"
(cd "$src" && sha256sum -c "$here/R12.sha256")
python3 "$here/tests/test_peer_ack.py" "$q6"
python3 "$here/tests/test_ready.py" "$src"
python3 "$here/tests/test_ready_combined.py" "$src"
python3 "$here/tests/test_owner.py" "$q6"
python3 "$here/tests/test_media.py" "$src"
python3 "$here/r12-ram-gate.py" self-test
python3 -B "$here/test_diagnostics.py"
# The current experimental control path may read state and inspect identity;
# no DMA allocation or mapped command can exist anywhere in q6core.c.
python3 - "$src" <<'PY'
from pathlib import Path
import sys
d=Path(sys.argv[1])/'sound/soc/qcom/qdsp6'
c=(d/'q6core.c').read_text()
m=(d/'flame-media.c').read_text()
assert c.count('apr_send_pkt(')==1
for bad in ('dma_alloc_coherent(', 'dma_free_coherent(', 'fl_avcs_xfer(', 'iommu_map(', 'iommu_attach_device('):
    assert bad not in c, bad
assert '"Flame AVCS R12 Command"' in m and '"Flame AVCS R12 Result"' in m
assert '"Flame Media Command"' not in m and '"Flame Media Result"' not in m
assert '#define FM_VERSION 12' in m and 'if (mode != 1)' in m
f=c[c.index('int q6core_flame_register_mapped('):c.index('static int q6core_flame_register_verified_blob(')]
assert '*step = 40;' in f and 'ret = -EOPNOTSUPP;' in f
tx=m[m.index('static int fm_transaction('):m.index('static int fm_run(')]
assert tx.count('q6core_flame_require_adsp_ready(')==1
assert tx.count('q6core_flame_register_mapped(')==1
for bad in ('q6afe_flame_static_prepare(', 'q6asm_open_write(', 'q6adm_open(', 'q6asm_cmd(', 'q6core_flame_global_ack_ticket('):
    assert bad not in tx, bad
assert 'return ret ?: -EPROTO;' in tx
print('combined R12 static path PASS: one normal APR query, no mapping/data plane, strict new mixer control, owner STOP')
PY
