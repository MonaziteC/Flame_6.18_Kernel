/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef FLAME_STAGE_H
#define FLAME_STAGE_H
#include <linux/types.h>
struct qcom_tzmem_pool;
/* Zero initialize. Caller serializes and owns the pool until release.
 * Ordinary staging only. No DMA-BUF registration or secure ownership. */
struct flame_stage {
    void *data;
    size_t len;
};
int flame_stage_alloc(struct flame_stage *s, struct qcom_tzmem_pool *pool,
                      size_t len, size_t limit);
void flame_stage_free(struct flame_stage *s);
int flame_stage_write(struct flame_stage *s, size_t off, const void *src, size_t n);
#endif
