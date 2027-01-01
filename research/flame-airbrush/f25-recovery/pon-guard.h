// SPDX-License-Identifier: GPL-2.0-only
#ifndef FLAME_AB_PON_GUARD_H
#define FLAME_AB_PON_GUARD_H
/* Used only with exclusive descriptors. Never cycle PON to retry. */
static int abc_pon_start(struct gpio_desc *pon, struct gpio_desc *ready, bool *owned)
{
	int val, ret;

	if (*owned)
		return -EBUSY;
	val = gpiod_get_value_cansleep(ready);
	if (val)
		return val < 0 ? val : -EBUSY;
	val = gpiod_get_value_cansleep(pon);
	if (val)
		return val < 0 ? val : -EBUSY;
	/* An errored output command may already have changed the pin. */
	*owned = true;
	ret = gpiod_direction_output(pon, 1);
	if (ret)
		return ret;
	msleep(2);
	ret = read_poll_timeout(gpiod_get_value_cansleep, val, val != 0,
				100, 15000, false, ready);
	return val < 0 ? val : ret;
}

static int abc_pon_stop(struct gpio_desc *pon, struct gpio_desc *ready, bool *owned)
{
	int val, ret;

	if (!*owned)
		return 0;
	/* Ensure output direction even if the earlier GPIO call returned error. */
	ret = gpiod_direction_output(pon, 0);
	if (ret)
		return ret;
	val = gpiod_get_value_cansleep(pon);
	if (val)
		return val < 0 ? val : -EIO;
	ret = read_poll_timeout(gpiod_get_value_cansleep, val, val <= 0,
				100, 15000, false, ready);
	if (ret || val < 0)
		return val < 0 ? val : ret;
	*owned = false;
	return 0;
}
#endif
