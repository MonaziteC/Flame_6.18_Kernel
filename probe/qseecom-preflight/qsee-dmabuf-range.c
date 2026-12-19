// SPDX-License-Identifier: GPL-2.0-only
#include <linux/dma-buf.h>
#include <linux/err.h>
#include <linux/errno.h>
#include "qsee-dmabuf-range.h"

/*
 * Resolve fd exactly once so replacing or closing the caller's descriptor
 * cannot make later checks refer to a different object. Require a nonempty
 * extent before any future attach/map action. Failure never acquires a
 * lasting reference or overwrites existing state.
 */
int flame_qsee_dmabuf_hold(struct flame_qsee_dmabuf_range *range, int fd,
			   u64 offset, u64 length)
{
	struct dma_buf *buf;
	u64 size;

	if (!range || !length)
		return -EINVAL;
	if (range->buf)
		return -EBUSY;
	if (fd < 0)
		return -EBADF;

	buf = dma_buf_get(fd);
	if (IS_ERR(buf))
		return PTR_ERR(buf);

	size = buf->size;
	if (offset > size || length > size - offset) {
		dma_buf_put(buf);
		return -ERANGE;
	}

	range->buf = buf;
	range->offset = (size_t)offset;
	range->length = (size_t)length;
	return 0;
}

void flame_qsee_dmabuf_release(struct flame_qsee_dmabuf_range *range)
{
	struct dma_buf *buf;

	if (!range || !range->buf)
		return;

	buf = range->buf;
	range->buf = NULL;
	range->offset = 0;
	range->length = 0;
	dma_buf_put(buf);
}
