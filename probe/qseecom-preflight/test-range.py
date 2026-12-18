#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Compile the real helper unchanged against mocked fd/reference operations."""
import os
import shlex
import subprocess
import tempfile
from pathlib import Path

DIRECTORY = Path(__file__).resolve().parent
MOCK_HEADERS = {
    "types.h": "#include <stddef.h>\n#include <stdint.h>\ntypedef uint64_t u64;\n",
    "dma-buf.h": """#include <stddef.h>
struct dma_buf { size_t size; unsigned refs; };
struct dma_buf *dma_buf_get(int fd);
void dma_buf_put(struct dma_buf *buf);
""",
    "errno.h": "#define EINVAL 22\n#define EBADF 9\n#define EBUSY 16\n#define ERANGE 34\n",
    "err.h": """#include <stdint.h>
#define ERR_PTR(x) ((void *)(intptr_t)(x))
#define IS_ERR(x) ((uintptr_t)(x) >= (uintptr_t)-4095)
#define PTR_ERR(x) ((intptr_t)(x))
""",
}

TEST_SOURCE = r"""
#include <assert.h>
#include <limits.h>
#include <stdint.h>
#include <stdio.h>
#include <linux/dma-buf.h>
#include <linux/err.h>
#include <linux/errno.h>
#include "qsee-dmabuf-range.h"

static struct dma_buf first = { 4096, 0 }, second = { 1024, 0 };
static struct dma_buf max = { SIZE_MAX, 0 };
static struct dma_buf *fd0;
static unsigned get_count, put_count;

struct dma_buf *dma_buf_get(int fd)
{
	++get_count;
	if (fd == 1)
		return ERR_PTR(-EINVAL); /* open, but not a dma-buf */
	if (fd != 0 || !fd0)
		return ERR_PTR(-EBADF);
	++fd0->refs;
	return fd0;
}

void dma_buf_put(struct dma_buf *buf)
{
	assert(buf && buf->refs == 1);
	++put_count;
	--buf->refs;
}

int main(void)
{
	struct flame_qsee_dmabuf_range range = { 0 };

	flame_qsee_dmabuf_release(NULL);
	flame_qsee_dmabuf_release(&range);
	assert(flame_qsee_dmabuf_hold(NULL, 0, 0, 1) == -EINVAL);
	assert(flame_qsee_dmabuf_hold(&range, 0, 0, 0) == -EINVAL);
	assert(flame_qsee_dmabuf_hold(&range, -1, 0, 1) == -EBADF);
	assert(!get_count && !put_count);
	assert(flame_qsee_dmabuf_hold(&range, 1, 0, 1) == -EINVAL);
	assert(flame_qsee_dmabuf_hold(&range, 0, 0, 1) == -EBADF);
	assert(!put_count);

	fd0 = &first;
	assert(flame_qsee_dmabuf_hold(&range, 0, 4097, 1) == -ERANGE);
	assert(flame_qsee_dmabuf_hold(&range, 0, 4096, 1) == -ERANGE);
	assert(flame_qsee_dmabuf_hold(&range, 0, 0, 4097) == -ERANGE);
	assert(flame_qsee_dmabuf_hold(&range, 0, 4095, 2) == -ERANGE);
	assert(flame_qsee_dmabuf_hold(&range, 0, UINT64_MAX, 2) == -ERANGE);
	assert(flame_qsee_dmabuf_hold(&range, 0, 2, UINT64_MAX) == -ERANGE);
	assert(!range.buf && !range.offset && !range.length && !first.refs);
	assert(put_count == 6);

	assert(flame_qsee_dmabuf_hold(&range, 0, 0, 4096) == 0);
	assert(range.buf == &first && !range.offset && range.length == 4096 && first.refs == 1);
	fd0 = &second; /* descriptor replaced while the first object is still held */
	assert(flame_qsee_dmabuf_hold(&range, 0, 0, 1) == -EBUSY);
	assert(range.buf == &first && first.refs == 1 && !second.refs);
	flame_qsee_dmabuf_release(&range);
	flame_qsee_dmabuf_release(&range);
	assert(!range.buf && !range.offset && !range.length && !first.refs);
	assert(put_count == 7);
	assert(flame_qsee_dmabuf_hold(&range, 0, 1023, 1) == 0);
	assert(range.buf == &second && range.offset == 1023 && range.length == 1);
	fd0 = NULL; /* closure is not allowed to replace/drop the borrowed ref */
	assert(range.buf == &second && second.refs == 1);
	flame_qsee_dmabuf_release(&range);
	assert(!second.refs && put_count == 8);

	fd0 = &max;
	assert(flame_qsee_dmabuf_hold(&range, INT_MAX, 0, 1) == -EBADF);
	assert(flame_qsee_dmabuf_hold(&range, 0, SIZE_MAX - 1, 1) == 0);
	assert(range.offset == SIZE_MAX - 1 && range.length == 1);
	flame_qsee_dmabuf_release(&range);
	assert(flame_qsee_dmabuf_hold(&range, 0, SIZE_MAX - 1, 2) == -ERANGE);
	assert(put_count == 10 && !max.refs);
	assert(get_count == 13);
	puts("DMA-BUF range: exact bounds, invalid fd/type, overflow, fd replacement and balanced refs pass");
}
"""

with tempfile.TemporaryDirectory() as d:
    temporary = Path(d)
    linux = temporary / "linux"
    linux.mkdir()
    for name, content in MOCK_HEADERS.items():
        (linux / name).write_text(content)
    harness = temporary / "test.c"
    harness.write_text(TEST_SOURCE)
    exe = temporary / "test"
    subprocess.run(shlex.split(os.environ.get("HOSTCC", "cc"))
                   + ["-std=c11", "-Wall", "-Wextra", "-Werror", "-O2",
                      "-fsanitize=undefined", "-fno-sanitize-recover=all",
                      "-I", d, "-I", str(DIRECTORY), str(harness),
                      str(DIRECTORY / "qsee-dmabuf-range.c"), "-o", str(exe)], check=True)
    subprocess.run([str(exe)], check=True)
