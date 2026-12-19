#!/usr/bin/env python3
"""Build-only B2 ordinary-memory profile. No matching node in the boot DT."""
from pathlib import Path

p = Path("mod/qseecom/qseecom.c")
s = p.read_text()

def splice(start, end, replacement):
    global s
    if s.count(start) != 1:
        raise ValueError(start)
    i = s.index(start)
    j = s.index(end, i + len(start))
    s = s[:i] + replacement + s[j:]

def change(old, new, count=1):
    global s
    if s.count(old) != count:
        raise ValueError(old)
    s = s.replace(old, new)

# B2 6ef255005ceaae118d35fba8585de7ba1d4d5efb drivers/misc/qseecom.c
# uses attach/map/unmap/detach, without the later vendor SHM bridge.
# Only model ordinary, contiguous test allocations, not protected heaps.
splice("static int qseecom_destroy_bridge_callback(", "static int qseecom_dmabuf_map(", "")
splice("new_attach = dma_buf_attach(new_dma_buf, qseecom.dev);", "if (IS_ERR_OR_NULL(new_attach))", """
    /* Test fixture constraint only. An exporter name is not an ownership proof. */
    if (!new_dma_buf->exp_name || strcmp(new_dma_buf->exp_name, "system")) {
        ret = -EOPNOTSUPP;
        goto err_put;
    }
    new_attach = dma_buf_attach(new_dma_buf, qseecom.dev);
    """)
splice("ret = qseecom_create_bridge_for_secbuf(", "*sgt = new_sgt;", """
    /* No SG flattening, truncation, or assumptions about IOMMU translations. */
    if (!new_sgt->sgl || new_sgt->orig_nents != 1 || new_sgt->nents != 1 ||
        !new_dma_buf->size || sg_dma_len(new_sgt->sgl) != new_dma_buf->size ||
        new_sgt->sgl->length != new_dma_buf->size) {
        ret = -EOPNOTSUPP;
        goto err_unmap_attachment;
    }
    """)
change("ret = PTR_ERR(new_sgt);", "ret = new_sgt ? PTR_ERR(new_sgt) : -EIO;")
splice("static int qseecom_register_heap_shmbridge(", "static int qseecom_probe(", "")
change('compatible = "qcom,qseecom"', 'compatible = "test,flame-b2-ordinary-only"')
change("flame_pool = devm_qcom_tzmem_pool_new", """
    /* This profile must never bind to a normal device, even by platform name. */
    if (!of_device_is_compatible(pdev->dev.of_node, "test,flame-b2-ordinary-only") ||
        !of_machine_is_compatible("linux,dummy-virt") ||
        of_find_property(pdev->dev.of_node, "qseecom_ta_mem", NULL) ||
        of_find_property(pdev->dev.of_node, "qseecom_mem", NULL) ||
        of_find_property(pdev->dev.of_node, "user_contig_mem", NULL)) {
        dev_notice(&pdev->dev, "FLAME_REJECT_BRIDGE_REQUIRED\\n");
        return -EOPNOTSUPP;
    }
    flame_pool = devm_qcom_tzmem_pool_new""")
splice("rc = qseecom_register_shmbridge(pdev);", "rc = qseecom_init_control();", "")
change("goto exit_unregister_bridge;", "return rc;", 2)
change("exit_unregister_bridge:", "")
change("qseecom_deregister_shmbridge();", "", 2)
if 'qtee_shmbridge_' in s or 'mem_buf_dma_buf_' in s:
    raise ValueError("mixed memory profiles")
p.write_text(s)
