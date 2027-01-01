// SPDX-License-Identifier: GPL-2.0-only
/*
 * Future, built-in, owner-internal Airbrush PMIC readback ONLY. No registration,
 * sysfs attrs, module init, DT change or caller in R13/R14 release.
 * Called from an already-powered, independently qualified PMIC owner's manual
 * work path at a stable desktop, never from probe/remove/suspend callbacks.
 */
#include <linux/atomic.h>
#include <linux/delay.h>
#include <linux/device.h>
#include <linux/device/driver.h>
#include <linux/errno.h>
#include <linux/gpio/consumer.h>
#include <linux/gpio/driver.h>
#include <linux/i2c.h>
#include <linux/mutex.h>
#include <linux/of.h>
#include <linux/platform_device.h>
#include <linux/pm_runtime.h>
#include <linux/regmap.h>
#include <linux/string.h>

#ifdef MODULE
#error "future Airbrush observer is built-in owner-internal only; never load separately"
#endif
#include "owner-read.h"
#include "read-sequence.h"
#define BUS_PATH "/soc@0/geniqup@cc0000/i2c@c84000"
#define PM_GPIO "/soc@0/spmi@c440000/pmic@4/gpio@c000"
#define TLMM "/soc@0/pinctrl@3100000"
static atomic_t spent = ATOMIC_INIT(0);
struct obs {
	struct i2c_client *c;
	struct gpio_desc *pon, *ready;
	struct regmap *ready_map;
};
static bool same_node(const struct device *d, const char *path)
{
	struct device_node *expected;
	bool same;
	if (!d || !d->of_node)
		return false;
	/* Modern unflattened full_name may contain just the unit name. */
	expected=of_find_node_by_path(path);
	same=expected && d->of_node==expected;
	of_node_put(expected);
	return same;
}
static bool drv(struct device *dev, const char *name)
{
	return dev && dev->driver && !strcmp(dev->driver->name, name);
}
static struct device *gpio_parent(struct gpio_desc *pin, unsigned int off)
{
	struct gpio_device *g = gpiod_to_gpio_device(pin);
	struct device *d;

	if (IS_ERR_OR_NULL(g) || gpio_device_get_desc(g, off) != pin)
		return NULL;
	d = gpio_device_to_device(g);
	return d ? d->parent : NULL;
}
/* GPIO11 = index 10, base 0xc000 + 10*0x100. Exact PM8150L SPMI GPIO
 * platform and its parent bank are checked before any reads. Offsets/masks
 * from ACK pinctrl-spmi-gpio.c; no array, arbitrary address, or cached pinconf.
 * Handle LV/MV only with VIN1 supported: others fail closed.
 */
static int matching(struct regmap *m, u8 off, u8 mask, u8 expected)
{
	unsigned int v;
	int ret=regmap_read_bypassed(m, 0xca00U+off, &v);
	return ret ? ret : ((v & mask)==expected ? 0 : -EPROTO);
}
static int sample(void *ctx)
{
	struct obs *o = ctx;
	unsigned int st;
	int ret;
	if ((ret = matching(o->ready_map, 0x04, 0xff, 0x10))) return ret;
	if ((ret = regmap_read_bypassed(o->ready_map, 0xca05, &st))) return ret;
	if (st!=0x11 && st!=0x12 && st!=0x13) return -EOPNOTSUPP;
	/* All bits are independently read each time; don't use cached regmap. */
	if ((ret=matching(o->ready_map,0x40,0x3,0)) ||  /* digital input */
	    (ret=matching(o->ready_map,0x41,0x7,1)) ||  /* VIN1 */
	    (ret=matching(o->ready_map,0x42,0x7,5)) ||  /* bias disabled */
	    (ret=matching(o->ready_map,0x43,0x80,0)) || /* no DTEST */
	    (ret=matching(o->ready_map,0x44,0xf,0)) ||  /* normal function */
	    (ret=matching(o->ready_map,0x46,0x80,0x80))) return ret;
	if ((ret=matching(o->ready_map,0x10,1,1))) return ret; /* PMIC READY live */
	/* TLMM .get samples the GPIO input bit, not the output latch. */
	ret=gpiod_get_direction(o->pon);
	if (ret<0) return ret;
	if (ret!=0) return -EHOSTDOWN;
	ret=gpiod_get_raw_value_cansleep(o->pon);
	return ret<0 ? ret : ret==1 ? 0 : -EHOSTDOWN;
}
static int once(void *ctx)
{
	return atomic_cmpxchg(&spent,0,1)==0 ? 0 : -EALREADY;
}
static int read_id(void *ctx)
{
	struct obs *o=ctx;
	union i2c_smbus_data data={};
	int ret=__i2c_smbus_xfer(o->c->adapter,0x66,0,I2C_SMBUS_READ,
			0x00,I2C_SMBUS_BYTE_DATA,&data);
	return ret<0 ? ret : ret==0 ? data.byte : -EIO;
}
static void gap(void *ctx)
{
	usleep_range(200,300);
}

int flame_ab_observe_powered_once(struct i2c_client *c,
		const struct device_driver *owner, struct mutex *power_state,
		struct gpio_desc *pon, struct gpio_desc *ready, u8 *out)
{
	struct device *r, *t, *ctrl, *bank, *locks[5];
	struct obs o={.c=c,.pon=pon,.ready=ready};
	static const struct flame_seq_ops ops={sample,once,read_id,gap};
	int n=0,ret=-EBUSY;
	u32 base;

	if (IS_ERR_OR_NULL(c) || !owner || !power_state || !out ||
	    IS_ERR_OR_NULL(pon) || IS_ERR_OR_NULL(ready) || !c->adapter)
		return -EINVAL;
	/* The owner callback/managed dependency is the lifetime proof of its own
	 * references, not get_device() on a pointer obtained without ownership. */
	if (c->addr!=0x66 || c->flags || !of_machine_is_compatible("google,floral-sm8150") ||
	    !same_node(&c->dev,BUS_PATH "/s2mpg01@66") ||
	    !of_device_is_compatible(c->dev.of_node,"samsung,s2mpg01"))
		return -ENODEV;
	if (!mutex_trylock(power_state)) return -EBUSY;
	ctrl=c->adapter->dev.parent;
	r=gpio_parent(ready,10);
	t=gpio_parent(pon,29);
	if (!same_node(&c->adapter->dev,BUS_PATH) || !same_node(ctrl,BUS_PATH) ||
	    !same_node(r,PM_GPIO) || !same_node(t,TLMM) ||
	    !same_node(r->parent,"/soc@0/spmi@c440000/pmic@4") ||
	    gpiod_is_active_low(ready) || gpiod_is_active_low(pon)) {
		ret=-ENODEV; goto done;
	}
	bank=r->parent;
	/* Try-only device-core leases; don't acquire a blocking parent lock
	 * while the remover might already be waiting for this manual callback. */
	locks[0]=ctrl; locks[1]=bank; locks[2]=r; locks[3]=t; locks[4]=&c->dev;
	while (n<ARRAY_SIZE(locks)) {
		if (!device_trylock(locks[n])) goto done;
		n++;
	}
	if (c->dev.driver!=owner || ctrl->bus!=&platform_bus_type ||
	    r->bus!=&platform_bus_type || t->bus!=&platform_bus_type ||
	    !drv(ctrl,"geni_i2c") || !drv(r,"qcom-spmi-gpio") ||
	    !drv(t,"sm8150-pinctrl") || !bank->driver ||
	    of_property_read_u32(r->of_node,"reg",&base) || base!=0xc000 ||
	    !i2c_check_functionality(c->adapter,I2C_FUNC_SMBUS_READ_BYTE_DATA)) {
		ret=-ENODEV; goto done;
	}
	o.ready_map=dev_get_regmap(bank,NULL);
	if (!o.ready_map || regmap_get_device(o.ready_map)!=bank) {
		ret=-ENODEV; goto done;
	}
	/* No runtime wake. If GENI is idle this narrow variant cannot observe.
	 * No transport retry configured above what native controller must do. */
	ret=pm_runtime_get_if_in_use(ctrl);
	if (ret<=0) { ret=ret<0?ret:-EHOSTDOWN; goto done; }
	if (c->adapter->retries || !i2c_trylock_bus(c->adapter,I2C_LOCK_SEGMENT))
		ret=-EBUSY;
	else {
		ret=flame_obs_seq(&ops,&o,out);
		i2c_unlock_bus(c->adapter,I2C_LOCK_SEGMENT);
	}
	pm_runtime_put_autosuspend(ctrl); /* allow ordinary idle policy again */
done:
	while (n) device_unlock(locks[--n]);
	mutex_unlock(power_state);
	return ret;
}
