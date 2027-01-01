// SPDX-License-Identifier: GPL-2.0-only
/* Floral B0 normal ROM boot. No OTP bypass, boost or DDR programming. */
#include "sequence.h"
struct abc_io {
	int (*read)(void *, unsigned int);
	int (*write)(void *, unsigned int, unsigned int);
	void (*delay)(unsigned int);
	void *ctx;
	struct ab_sequence rails;
};
struct abc_ctl { unsigned char reg, off, on; };
static const struct abc_ctl abc_controls[AB_COUNT] = {
	[SMPS2] = {0x0f, 0x18, 0xd8}, [LDO1] = {0x13, 0x2c, 0xec},
	[SMPS3] = {0x11, 0x18, 0xd8}, [LDO4] = {0x16, 0x24, 0xa4},
	[LDO5] = {0x17, 0x2c, 0xec}, [SMPS1] = {0x0d, 0x38, 0xf8},
	[LDO3] = {0x15, 0x24, 0xa4}, [LDO2] = {0x14, 0x10, 0x90},
};

static int abc_checked(struct abc_io *io, unsigned int reg, unsigned int data)
{
	int ret = io->write(io->ctx, reg, data);

	if (ret < 0)
		return ret;
	ret = io->read(io->ctx, reg);
	if (ret < 0)
		return ret;
	return (unsigned int)ret == data ? 0 : -EIO;
}

static int abc_switch(void *ptr, unsigned int index, int on)
{
	struct abc_io *io = ptr;
	const struct abc_ctl *r = &abc_controls[index];
	int ret = abc_checked(io, r->reg, on ? r->on : r->off);

	/* A failed I2C transaction can still have changed the hardware. */
	if (on && ret)
		io->rails.held++;
	if (on)
		io->delay(200);
	else if (index == LDO3 || index == SMPS3 || index == LDO4)
		io->delay(index == LDO3 ? 2000 : index == SMPS3 ? 4000 : 8000);
	return ret;
}

static int abc_pgood(struct abc_io *io, int on)
{
	int a = io->read(io->ctx, 0x37);
	int ret;

	if (a < 0)
		return a;
	ret = abc_checked(io, 0x37, (a & ~1) | !!on);
	if (ret)
		return ret;
	a = io->read(io->ctx, 0x36);
	if (a < 0)
		return a;
	return abc_checked(io, 0x36, a | 0x10);
}

static int abc_prepare(struct abc_io *io, unsigned int expected)
{
	int val, i;

	if (io->rails.held)
		return -EBUSY;
	val = io->read(io->ctx, 0);
	if (val < 0)
		return val;
	if ((unsigned int)val != expected)
		return -ENODEV;
	for (i = 0; i < AB_COUNT; i++) {
		val = io->read(io->ctx, abc_controls[i].reg);
		if (val < 0)
			return val;
		if (val & (i == LDO2 || i == LDO3 || i == LDO4 ? 0x80 : 0xc0))
			return -EBUSY;
	}
	val = abc_checked(io, 0x18, 0x58);
	if (!val)
		val = abc_checked(io, 0x1c, 0x28);
	if (!val)
		val = abc_checked(io, 0x37, 0);
	if (!val)
		val = abc_checked(io, 0x36, 0xf0);
	if (!val)
		val = abc_pgood(io, 0);
	if (val)
		return val;
	io->rails.set = abc_switch;
	io->rails.context = io;
	return ab_start(&io->rails);
}
