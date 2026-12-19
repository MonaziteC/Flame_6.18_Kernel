// SPDX-License-Identifier: GPL-2.0-only
#include <linux/module.h>
#include <linux/gfp.h>
#include <linux/mm.h>
#include <linux/firmware/qcom/qcom_tzmem.h>
#include "stage.h"

#if !IS_ENABLED(CONFIG_QCOM_TZMEM_MODE_GENERIC)
#error Flame staging requires generic TZMEM
#endif

int flame_stage_alloc(struct flame_stage *s, struct qcom_tzmem_pool *pool,
                      size_t len, size_t limit)
{
    void *p;

    if (!s || !len || !limit)
        return -EINVAL;
    if (s->data || s->len)
        return -EBUSY;
    if (len > limit || len > SIZE_MAX - (PAGE_SIZE - 1))
        return -E2BIG;
    if (IS_ERR_OR_NULL(pool))
        return -EINVAL;
    p = qcom_tzmem_alloc(pool, PAGE_ALIGN(len), GFP_KERNEL);
    if (IS_ERR_OR_NULL(p))
        return p ? PTR_ERR(p) : -ENOMEM;
    memset(p, 0, PAGE_ALIGN(len));
    s->data = p;
    s->len = len;
    return 0;
}

int flame_stage_write(struct flame_stage *s, size_t off, const void *src, size_t n)
{
    if (!s || !s->data || !src || !n)
        return -EINVAL;
    if (off > s->len || n > s->len - off)
        return -ERANGE;
    memmove((u8 *)s->data + off, src, n);
    return 0;
}

void flame_stage_free(struct flame_stage *s)
{
    if (!s || !s->data)
        return;
    memzero_explicit(s->data, PAGE_ALIGN(s->len));
    qcom_tzmem_free(s->data);
    *s = (struct flame_stage){};
}
