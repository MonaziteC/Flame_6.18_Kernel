// SPDX-License-Identifier: GPL-2.0-only
#pragma once
#ifdef __KERNEL__
struct dma_buf;
struct device;
bool flame_ion_buffer(const struct dma_buf *buf);
int flame_ion_register(struct device *dev);
#endif
static inline int flame_request_ok(unsigned mask, unsigned flags, unsigned long long len)
{
    return len && ((mask == (1u << 19) && flags == 1 && len <= (16u << 20)) ||
                   (mask == (1u << 27) && flags == 0 && len <= (20u << 20)));
}
