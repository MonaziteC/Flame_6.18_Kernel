// SPDX-License-Identifier: GPL-2.0-only
#include <linux/dma-buf.h>
#include <linux/iosys-map.h>
#include "flame-window.h"

int flame_cpu_window(const struct flame_qsee_dmabuf_range *r,
                     int (*visit)(void *, size_t, void *), void *arg)
{
    struct iosys_map map = IOSYS_MAP_INIT_VADDR(NULL);
    struct dma_buf *buf;
    int err, end;
    if (!visit || !r || !r->buf || !r->length)
        return -EINVAL;
    buf = r->buf;
    if (r->offset > buf->size || r->length > buf->size - r->offset)
        return -ERANGE;
    err = dma_buf_begin_cpu_access(buf, DMA_BIDIRECTIONAL);
    if (err)
        return err;
    err = dma_buf_vmap_unlocked(buf, &map);
    if (!err) {
        if (map.is_iomem || iosys_map_is_null(&map))
            err = -EOPNOTSUPP;
        else
            err = visit((u8 *)map.vaddr + r->offset, r->length, arg);
        dma_buf_vunmap_unlocked(buf, &map);
    }
    end = dma_buf_end_cpu_access(buf, DMA_BIDIRECTIONAL);
    return err ? err : end;
}
