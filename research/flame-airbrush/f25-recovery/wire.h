/* SPDX-License-Identifier: GPL-2.0-only */
/* Stock LP64 sync payload from include/uapi/linux/abc-pcie-dma.h at
 * 6ef255005ceaae118d35fba8585de7ba1d4d5efb. Padding is ABI padding:
 * stock fd occupies the low (LE) 32 bits of its union, not a u64 handle. */
struct ab_sync64 {
	unsigned int local_type, pad0;
	unsigned long long local, local_off;
	unsigned int remote_type, pad1;
	union { unsigned long long address; int fd; } remote;
	unsigned long long remote_off, bytes;
	unsigned int direction, pad2;
};

static inline int ab_sync_validate(const struct ab_sync64 *a)
{
	if (!a || !a->bytes || a->bytes > 0x7fffffffULL ||
	    (a->direction != 1 && a->direction != 2))
		return -EINVAL;
	/* Only the LP64, USER -> owned remote DMA_BUF (and reverse) path.
	 * Reject raw remote addresses, AP DMA_BUF import and unknown layouts. */
	if (a->local_type || a->remote_type != 1 || a->local_off)
		return -EOPNOTSUPP;
	if (a->remote.fd < 0)
		return -EBADF;
	if (!a->local || a->bytes - 1 > ~0ULL - a->local)
		return -EFAULT;
	return 0;
}

static inline int ab_remote_window(unsigned long long base,
			unsigned long long size, unsigned long long off,
			unsigned long long bytes, unsigned long long *out)
{
	if (!base || !bytes || !out || off > size || bytes > size - off ||
	    off > ~0ULL - base || bytes - 1 > ~0ULL - (base + off))
		return -ERANGE;
	*out = base + off;
	return 0;
}
