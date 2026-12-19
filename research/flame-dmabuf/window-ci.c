// SPDX-License-Identifier: GPL-2.0-only
// QEMU-only test. Never packaged into the phone image.
#include <linux/module.h>
#include <linux/mm.h>
#include "flame-window.h"
#include <linux/platform_device.h>
#include <linux/of.h>
#include <linux/firmware/qcom/qcom_tzmem.h>
#include "qcom_tzmem.h"
#include "stage.h"

#if !IS_ENABLED(CONFIG_QCOM_TZMEM_MODE_GENERIC)
#error This VM test must not enable the SHM bridge
#endif

static int test_pool(void)
{
    struct qcom_tzmem_pool_config cfg = {
        .policy = QCOM_TZMEM_POLICY_STATIC,
        .initial_size = PAGE_SIZE,
        .max_size = PAGE_SIZE,
    };
    struct flame_stage a = {}, b = {};
    struct platform_device *dev;
    struct qcom_tzmem_pool *pool;
    u8 value = 0x5a;
    int rc;

    if (!of_machine_is_compatible("linux,dummy-virt"))
        return -ENODEV;
    dev = platform_device_register_simple("flame-vm-dma", -1, NULL, 0);
    if (IS_ERR(dev))
        return PTR_ERR(dev);
    rc = qcom_tzmem_enable(&dev->dev);
    if (rc) {
        platform_device_unregister(dev);
        return rc;
    }
    /* ACK retains the device until this disposable guest powers off. */
    pool = qcom_tzmem_pool_new(&cfg);
    if (IS_ERR(pool))
        return PTR_ERR(pool);
    rc = -EIO;
    if (flame_stage_alloc(&a, pool, 37, PAGE_SIZE) ||
        memchr_inv(a.data, 0, 37) ||
        flame_stage_alloc(&a, pool, 1, PAGE_SIZE) != -EBUSY ||
        flame_stage_alloc(&b, pool, 1, PAGE_SIZE) != -ENOMEM ||
        b.data || b.len ||
        flame_stage_write(&a, 36, &value, 1) ||
        flame_stage_write(&a, 37, &value, 1) != -ERANGE ||
        ((u8 *)a.data)[36] != value)
        goto done;
    flame_stage_free(&a);
    flame_stage_free(&a);
    if (a.data || a.len || flame_stage_alloc(&b, pool, PAGE_SIZE, PAGE_SIZE) ||
        memchr_inv(b.data, 0, PAGE_SIZE))
        goto done;
    rc = 0;
done:
    flame_stage_free(&a);
    flame_stage_free(&b);
    qcom_tzmem_pool_free(pool);
    if (!rc)
        pr_notice("FLAME GENERIC TZMEM ALLOC EXHAUST REUSE PASS\n");
    return rc;
}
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
    rc = test_pool();
    if (rc)
        return rc;
    rc = -EINVAL;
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
