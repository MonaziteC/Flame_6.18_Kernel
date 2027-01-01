// SPDX-License-Identifier: GPL-2.0-only
#include <assert.h>
#include <errno.h>
#include <stdio.h>
#include "cold.h"
struct fake { int reg[64], count, fail, stuck; };
static int rd(void *arg, unsigned int r)
{
	struct fake *f = arg;

	return ++f->count == f->fail ? -EIO : f->reg[r];
}
static int wr(void *arg, unsigned int r, unsigned int data)
{
	struct fake *f = arg;

	f->reg[r] = data;
	return ++f->count == f->fail || f->stuck ? -EIO : 0;
}
static unsigned int elapsed;
static void delay(unsigned int us) { elapsed += us; }
int main(void)
{
	for (int i = 0; i <= 39; i++) {
		struct fake f = {.fail = i};
		struct abc_io io = {.read = rd, .write = wr, .delay = delay, .ctx = &f};

		elapsed = 0;
		f.reg[0] = 123; /* synthetic */
		f.reg[0x37] = 6;
		int result = abc_prepare(&io, 123);
		if (i) {
			assert(result < 0 && !io.rails.held);
		} else {
			assert(!result && io.rails.held == 8 && elapsed == 1600);
			assert(!abc_pgood(&io, 1) && f.reg[0x37] == 1);
			assert(!abc_pgood(&io, 0) && f.reg[0x37] == 0);
			f.stuck = 1;
			assert(ab_stop(&io.rails) == -EIO && io.rails.held == 8);
			f.stuck = 0;
			assert(!ab_stop(&io.rails) && elapsed == 15600);
		}
		for (int j = 0; j < AB_COUNT; j++)
			assert(!(f.reg[abc_controls[j].reg] & 0x80));
		f.fail = 0;
		assert(abc_prepare(&io, 122) == -ENODEV);
		f.reg[0x14] = 0x90;
		assert(abc_prepare(&io, 123) == -EBUSY);
	}
	puts("PASS PMIC read/write failure sweep and rollback");
}
