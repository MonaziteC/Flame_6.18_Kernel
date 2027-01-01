// SPDX-License-Identifier: GPL-2.0-only
#include <assert.h>
#include <errno.h>
#include <stdio.h>
#include "span.h"
#include "irq.h"

int main(void)
{
	struct ab_chunk c[257];
	unsigned long cases = 0;

	for (unsigned int len = 2; len <= 257; len++)
		for (unsigned int split = 1; split < len; split++)
			for (unsigned int cap = 1; cap <= 256; cap *= 2) {
				struct ab_plan p = {c, 257, 0, cap, len, 1024, ~0ULL};
				unsigned int done = 0;

				assert(!ab_append(&p, 2048, split));
				assert(!ab_append(&p, 4096, 4096));
				assert(!p.left);
				for (unsigned int i = 0; i < p.count; i++) {
					assert(c[i].remote == 1024 + done);
					assert(c[i].ap == (done < split ? 2048 + done : 4096 + done - split));
					assert(c[i].bytes && c[i].bytes <= cap);
					done += c[i].bytes;
				}
				assert(done == len);
				cases++;
			}
	struct ab_plan p = {c, 1, 0, 4, 8, 1024, 0xffffffff};
	assert(ab_append(&p, 0xfffffffc, 8) == -ERANGE);
	assert(ab_append(&p, 0, 0) == -EINVAL);
	assert(ab_append(&p, 0, 8) == -ENOSPC);
	p.remote = ~0ULL;
	assert(ab_append(&p, 0, 4) == -ERANGE);
	for (unsigned int n = 1; n <= 128; n++) {
		for (unsigned int fault = 0; fault <= n; fault++) {
			struct ab_progress q = {AB_ACTIVE, 0, n, 0};
			for (unsigned int i = 0; i < fault; i++) {
				assert(!ab_event(&q, 0x20002));
				assert(ab_event(&q, 1));
			}
			if (fault == n) {
				ab_expire(&q);
				assert(q.phase == AB_DONE && !q.error);
			} else {
				struct ab_progress late = q;
				ab_expire(&late);
				assert(!ab_event(&late, 1) && late.error == -ETIMEDOUT);
				assert(ab_event(&q, 0x10000 | (fault & 1)));
				assert(q.phase == AB_FAULT && q.error == -EIO);
			}
			assert(!ab_event(&q, 1) && q.index == fault);
		}
	}
	printf("PASS %lu split plans, bounds and IRQ matrix\n", cases);
}
