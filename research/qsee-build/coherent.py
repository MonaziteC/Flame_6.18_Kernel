#!/usr/bin/env python3
"""Only the pinned ACK generic coherent pool, never imported DMA-BUFs."""
from collections import Counter
from pathlib import Path
import re

source = Path("mod/qseecom/qseecom.c")
text = source.read_text()
ack = Path("common/drivers/firmware/qcom/qcom_tzmem.c").read_text()
if "area->vaddr = dma_alloc_coherent(" not in ack or "flame_stage_alloc(&stage, flame_pool" not in text:
    raise SystemExit("unverified allocator")
expected = Counter({"shm": 6, "ptr_svc->sglistinfo_shm": 4,
                    "data->sglistinfo_shm": 6, "shmin": 1, "shmout": 2})
seen = Counter()
def order(match):
    name = match[1]
    seen[name] += 1
    read = text[match.end():].lstrip().startswith("K_COPY_TO_USER(")
    if read != (name == "shmout" and seen[name] == 2):
        raise SystemExit("unexpected transfer direction")
    print(text.count("\n",0,match.start())+1, name, "acquire" if read else "publish")
    # No cache maintenance for coherent kernel scratch. Use full-system
    # ordering at the firmware boundary. This does not grant ownership.
    return "rmb(); /* coherent scratch after completion */" if read else "wmb(); /* publish coherent scratch */"

result = re.sub(r"qtee_shmbridge_flush_shm_buf\(\s*&([a-z_>\-]+)\);", order, text)
if seen != expected or "qtee_shmbridge_flush_shm_buf" in result:
    raise SystemExit(f"unexpected scratch buffers: {seen}")
source.write_text(result)
