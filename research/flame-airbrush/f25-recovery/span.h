// SPDX-License-Identifier: GPL-2.0-only
/* Produce a bounded descriptor plan, never submit from this walker. */
struct ab_chunk {
	unsigned long long ap, remote;
	unsigned int bytes;
};

struct ab_plan {
	struct ab_chunk *chunks;
	unsigned int capacity, count, limit;
	unsigned long long left, remote, mask;
};

static inline int ab_append(struct ab_plan *p, unsigned long long ap,
			    unsigned long long len)
{
	unsigned long long n = len < p->left ? len : p->left;

	if (!n || !p->limit)
		return -EINVAL;
	if (ap > p->mask || n - 1 > p->mask - ap ||
	    n - 1 > ~0ULL - p->remote)
		return -ERANGE;
	while (n) {
		unsigned int bytes = n < p->limit ? n : p->limit;

		if (p->count >= p->capacity)
			return -ENOSPC;
		p->chunks[p->count++] = (struct ab_chunk){ ap, p->remote, bytes };
		n -= bytes;
		p->left -= bytes;
		if (n)
			ap += bytes;
		if (p->left) {
			if (bytes > ~0ULL - p->remote)
				return -ERANGE;
			p->remote += bytes;
		}
	}
	return 0;
}
