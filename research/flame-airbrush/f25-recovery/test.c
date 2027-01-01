// SPDX-License-Identifier: GPL-2.0-only
#include <assert.h>
#include <errno.h>
#include <stdio.h>
#include "sequence.h"

struct mock { int up, down, n; };

static int step(void *data, unsigned int rail, int on)
{
	struct mock *m = data;
	int i = rail;

	assert(i == m->n - !on);
	if (on && i == m->up)
		return -EIO;
	if (!on && i == m->down)
		return -ETIMEDOUT;
	m->n += on ? 1 : -1;
	return 0;
}

int main(void)
{
	int count = 0;
	int retries = 0;

	for (int up = 0; up <= AB_COUNT; up++) {
		for (int down = -1; down < up; down++) {
			struct mock m = {up, down, 0};
			struct ab_sequence s = {.set = step, .context = &m};
			int error = down < 0 ? 0 : -ETIMEDOUT;

			if (up == AB_COUNT) {
				assert(!ab_start(&s));
				assert(ab_start(&s) == -EBUSY);
				assert(ab_stop(&s) == error);
			} else {
				assert(ab_start(&s) == -EIO);
				assert(s.rollback == error);
			}
			assert(m.n == down + 1 && (int)s.held == m.n);
			if (m.n)
				assert(ab_start(&s) == -EBUSY);
			if (m.n) {
				assert(ab_stop(&s) == -ETIMEDOUT);
				assert(m.n == down + 1 && (int)s.held == m.n);
				retries++;
			}
			m.down = -1;
			assert(!ab_stop(&s) && !m.n && !s.held);
			assert(!ab_stop(&s));
			count++;
		}
	}
	assert(count == 45 && retries == 36);
	printf("PASS %d power and rollback paths\n", count);
}
