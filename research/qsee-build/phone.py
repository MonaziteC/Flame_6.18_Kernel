#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Generate a separate Flame build. The original VM-only driver remains immutable."""
from pathlib import Path
import shutil

root = Path("phone-src")
dst = root/"drivers/misc/flame_security"
shutil.copytree("mod",dst,ignore=shutil.ignore_patterns("*.o","*.cmd",".*","*.mod","*.symvers","*.order"))
for f in ("flame-ion.c","flame-ion.h"):
    shutil.copyfile(Path("research/qsee-build")/f,dst/f)
for f in ("citadel.h","citadel-spi.c"):
    shutil.copyfile(Path("probe")/f,dst/f)
shutil.copyfile("research/qsee-build/flame-board.h",dst/"flame-board.h")
for f in ("qcom_scm.c","qcom_scm-smc.c","qseecom_scm.h"):
    shutil.copyfile(Path("scm-check")/f,root/"drivers/firmware/qcom"/f)

def once(s,old,new):
    if s.count(old)!=1:
        raise ValueError(old)
    return s.replace(old,new)

p=dst/"Makefile"
s=p.read_text().replace("$(src)","$(srctree)/drivers/misc/flame_security")
p.write_text(once(s,"obj-m :=","obj-y :=")+"\nobj-y += citadel-spi.o flame-ion.o\n")
with (dst.parent/"Makefile").open("a") as f:
    f.write("\nobj-y += flame_security/\n")

# The ACK system heap can prove exporter identity without a new module ABI.
with (root/"drivers/dma-buf/heaps/system_heap.c").open("a") as f:
    f.write("""
bool flame_is_system_buffer(const struct dma_buf *buf);
bool flame_is_system_buffer(const struct dma_buf *buf)
{
    return buf && buf->ops == &system_heap_buf_ops;
}
""")
p=dst/"qseecom/qseecom.c"
s=p.read_text()
start=s.index("/* This profile must never bind")
end=s.index("flame_pool = devm_qcom_tzmem_pool_new",start)
s=s[:start]+'''rc = flame_board_ready(pdev);
    if (rc)
        return dev_err_probe(&pdev->dev, rc, "Flame board prerequisites unavailable\\n");
    '''+s[end:]
s=once(s,'#include "stage.h"','#include "stage.h"\n#include "flame-board.h"')
s=once(s,'test,flame-b2-ordinary-only','google,flame-qseecom')
s=once(s,'!new_dma_buf->exp_name || strcmp(new_dma_buf->exp_name, "system")',
       '!flame_ion_buffer(new_dma_buf) && !flame_is_system_buffer(new_dma_buf)')
s=once(s,'new_sgt->sgl->length != new_dma_buf->size)',
       '''new_sgt->sgl->length != new_dma_buf->size ||
        sg_dma_address(new_sgt->sgl) != sg_phys(new_sgt->sgl))''')
s=once(s,'struct qseecom_command_scm_resp resp;\n\tint rc = 0;\n\n\tqseecom.qsee_version',
       'struct qseecom_command_scm_resp resp = {};\n\tint rc = 0;\n\n\tqseecom.qsee_version')
s=once(s,'atomic_set(&qseecom.qseecom_state, QSEECOM_STATE_READY);\n\treturn 0;\n\nexit_deinit_bus:',
       'atomic_set(&qseecom.qseecom_state, QSEECOM_STATE_READY);\n\tdev_info(&pdev->dev, "Flame QSEECom control ready\\n");\n\treturn 0;\n\nexit_deinit_bus:')
s=once(s,'rc = qseecom_create_device(pdev);\n\tif (rc)\n\t\tgoto exit_deinit_bus;', '''rc = qseecom_create_device(pdev);
    if (rc)
        goto exit_deinit_bus;
    rc = flame_ion_register(&pdev->dev);
    if (rc) {
        qseecom_destroy_device();
        goto exit_deinit_bus;
    }''')
s=once(s,'.name = "qseecom",','.name = "qseecom",\n        .suppress_bind_attrs = true,')
if 'linux,dummy-virt' in s or 'test,flame' in s:
    raise ValueError("unexpected VM device")
p.write_text(s)
