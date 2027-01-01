/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef FLAME_AB_POWERED_OWNER_H
#define FLAME_AB_POWERED_OWNER_H
struct i2c_client;
struct device_driver;
struct mutex;
struct gpio_desc;
/* Owner must hold a genuine lifetime/power reference from its own live
 * S2MPG01 instance. Descriptors are the owner's already-requested PON and
 * READY; no second client, dummy, raw GPIO lookup, sysfs or bool overrides.
 * Any other client is outside the API contract. Compile built-in only. */
int flame_ab_observe_powered_once(struct i2c_client *, const struct device_driver *,
	struct mutex *, struct gpio_desc *pon, struct gpio_desc *ready, u8 *out);
#endif
