/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef FLAME_QSEE_DMABUF_RANGE_H
#define FLAME_QSEE_DMABUF_RANGE_H

#include <linux/types.h>

struct dma_buf;

/*
 * Ordinary-world dma-buf reference and a validated extent. No physical
 * address, mapping, secure ownership, or permission is implied by holding it.
 * Initialize to zero. Calls on a state and any use of its borrowed reference
 * must be serialized by the owner; it is not a refcounted state object.
 */
struct flame_qsee_dmabuf_range {
	struct dma_buf *buf;
	size_t offset;
	size_t length;
};

int flame_qsee_dmabuf_hold(struct flame_qsee_dmabuf_range *range, int fd,
			   u64 offset, u64 length);
void flame_qsee_dmabuf_release(struct flame_qsee_dmabuf_range *range);

#endif
