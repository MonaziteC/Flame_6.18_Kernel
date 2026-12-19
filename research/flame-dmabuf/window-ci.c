// SPDX-License-Identifier: GPL-2.0-only
// QEMU-only test. Never packaged into the phone image.
#include <linux/module.h>
#include <linux/mm.h>
#include "flame-window.h"
#include "stage.h"
static int fd = -1;
module_param(fd, int, 0);

static int visit(void *ptr, size_t len, void *arg)
{
    u8 *p = ptr;
    if (len != 20 || memchr_inv(p, 0x31, len))
        return -EIO;
    if (!arg)
        return -ECANCELED;
    struct flame_stage view = { .data = p, .len = len };
    u8 pattern[20];
    memset(pattern, 0x56, sizeof(pattern));
    if (flame_stage_write(&view, SIZE_MAX, pattern, 1) != -ERANGE ||
        flame_stage_write(&view, 1, pattern, SIZE_MAX) != -ERANGE ||
        flame_stage_write(&view, len, pattern, 1) != -ERANGE ||
        flame_stage_write(&view, len-1, pattern, 2) != -ERANGE ||
        memchr_inv(p, 0x31, len))
        return -EIO;
    if (flame_stage_write(&view, 0, pattern, len-1) ||
        flame_stage_write(&view, len-1, pattern, 1))
        return -EIO;
    return 0;
}
static int __init test_window(void)
{
    struct flame_qsee_dmabuf_range r = {};
    struct flame_stage stage = {};
    int rc = -EINVAL;
    if (flame_stage_alloc(&stage, NULL, 0, PAGE_SIZE) != -EINVAL ||
        flame_stage_alloc(&stage, NULL, SIZE_MAX, SIZE_MAX) != -E2BIG ||
        flame_stage_alloc(&stage, NULL, PAGE_SIZE+1, PAGE_SIZE) != -E2BIG ||
        flame_stage_alloc(&stage, NULL, 64, PAGE_SIZE) != -EINVAL ||
        stage.data || stage.len)
        return -EIO;
    flame_stage_free(&stage);
    if (flame_qsee_dmabuf_hold(&r, fd, PAGE_SIZE * 2 - 1, 2) != -ERANGE ||
        flame_qsee_dmabuf_hold(&r, fd, U64_MAX, 1) != -ERANGE ||
        flame_qsee_dmabuf_hold(&r, fd, 0, 0) != -EINVAL ||
        flame_qsee_dmabuf_hold(&r, fd, PAGE_SIZE - 7, 20) ||
        flame_qsee_dmabuf_hold(&r, fd, 0, 1) != -EBUSY ||
        flame_cpu_window(&r, visit, NULL) != -ECANCELED)
        goto release;
    rc = flame_cpu_window(&r, visit, &r);
release:
    flame_qsee_dmabuf_release(&r);
    flame_qsee_dmabuf_release(&r);
    if (flame_cpu_window(&r, visit, &r) != -EINVAL)
        return -EIO;
    return rc;
}
module_init(test_window);
MODULE_IMPORT_NS("DMA_BUF");
MODULE_LICENSE("GPL");
