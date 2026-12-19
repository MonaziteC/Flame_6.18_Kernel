#!/usr/bin/env python3
"""Report dependencies hidden by inline fallbacks, separately from modpost."""
from pathlib import Path
import json
import sys

OWNERSHIP = ("mem_buf_dma_buf_exclusive_owner", "mem_buf_dma_buf_copy_vmperm",
             "mem_buf_dma_buf_set_destructor")
BRIDGE = tuple("qtee_shmbridge_" + n for n in ("is_enabled", "query", "register", "deregister"))

def inspect(config, symvers):
    enabled = set(config.splitlines())
    exports = {row.split()[1] for row in symvers.splitlines() if len(row.split()) >= 4}
    return dict(
        mem_buf_provider_configured=bool({"CONFIG_QCOM_MEM_BUF_DEV=y", "CONFIG_QCOM_MEM_BUF_DEV=m"} & enabled),
        absent_ownership_exports=sorted(set(OWNERSHIP)-exports),
        absent_bridge_exports=sorted(set(BRIDGE)-exports),
        generic_tzmem="CONFIG_QCOM_TZMEM_MODE_GENERIC=y" in enabled,
        scm_call_exported="qcom_scm_qseecom_call" in exports,
        protected_heap_runtime="unverified",
        phone_deployment=False)

if __name__ == "__main__":
    root = Path(sys.argv[1])
    report = inspect((root/"flame.config").read_text(), (root/"Module.symvers").read_text())
    print(json.dumps(report, indent=2))
    if not report["generic_tzmem"]:
        raise SystemExit("Unexpected TZMEM policy")
