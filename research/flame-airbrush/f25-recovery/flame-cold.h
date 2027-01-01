// SPDX-License-Identifier: GPL-2.0-only
#include <linux/i2c.h>
#include <linux/iopoll.h>
#include <linux/of.h>
#include <linux/clk.h>
#include <linux/gpio/consumer.h>
#include "cold.h"

struct floral_power {
	struct abc_io io;
	struct gpio_desc *pon, *ready, *patch;
	struct clk *ref;
	u32 id;
	bool powered, clocked;
};

static int floral_rd(void *ctx, unsigned int reg)
{
	return i2c_smbus_read_byte_data(ctx, reg);
}

static int floral_wr(void *ctx, unsigned int reg, unsigned int val)
{
	return i2c_smbus_write_byte_data(ctx, reg, val);
}

static void floral_delay(unsigned int us)
{
	usleep_range(us, us + 100);
}

static void floral_put(void *arg)
{
	clk_put(arg);
}

static int floral_get(struct device *dev, struct floral_power **out)
{
	struct device_node *root = dev->of_node, *bus, *profile;
	struct i2c_adapter *adapter;
	struct i2c_client *client;
	struct floral_power *b;
	u32 domain;
	int ret;

	if (!of_property_read_bool(root, "google,flame-abc-single-bar"))
		return 0;
	if (!of_device_is_compatible(of_root, "google,floral-sm8150") ||
	    !of_device_is_compatible(root, "qcom,pcie-sm8150") ||
	    of_property_read_u32(root, "linux,pci-domain", &domain) || domain != 1)
		return -ENODEV;
	b = devm_kzalloc(dev, sizeof(*b), GFP_KERNEL);
	if (!b)
		return -ENOMEM;
	profile = of_parse_phandle(root, "google,abc-profile", 0);
	if (!profile)
		return -EINVAL;
	if (!of_device_is_available(profile) ||
	    !of_device_is_compatible(profile, "google,flame-abc-b0-normal") ||
	    of_property_read_u32(profile, "google,expected-pmic-id", &b->id) ||
	    b->id > 255) {
		of_node_put(profile);
		return -EPERM;
	}
	bus = of_parse_phandle(profile, "i2c-bus", 0);
	b->ref = of_clk_get_by_name(profile, "ab_ref");
	of_node_put(profile);
	if (IS_ERR(b->ref)) {
		of_node_put(bus);
		return PTR_ERR(b->ref);
	}
	ret = devm_add_action_or_reset(dev, floral_put, b->ref);
	if (ret || !bus) {
		of_node_put(bus);
		return ret ?: -EINVAL;
	}
	adapter = of_get_i2c_adapter_by_node(bus);
	of_node_put(bus);
	if (!adapter)
		return -EPROBE_DEFER;
	client = devm_i2c_new_dummy_device(dev, adapter, 0x66);
	i2c_put_adapter(adapter);
	if (IS_ERR(client))
		return PTR_ERR(client);
	b->io = (struct abc_io){ .read = floral_rd, .write = floral_wr,
				 .delay = floral_delay, .ctx = client };
	b->ready = devm_gpiod_get(dev, "ab-pmic-ready", GPIOD_IN);
	if (IS_ERR(b->ready))
		return PTR_ERR(b->ready);
	b->pon = devm_gpiod_get(dev, "ab-pon", GPIOD_ASIS);
	if (IS_ERR(b->pon))
		return PTR_ERR(b->pon);
	b->patch = devm_gpiod_get(dev, "ab-fw-patch", GPIOD_ASIS);
	if (IS_ERR(b->patch))
		return PTR_ERR(b->patch);
	*out = b;
	return 0;
}

static int floral_off(struct floral_power *b)
{
	int ret;

	if (!b || !b->powered)
		return 0;
	if (b->clocked) {
		clk_disable_unprepare(b->ref);
		b->clocked = false;
	}
	ret = ab_stop(&b->io.rails);
	if (ret)
		return ret;
	ret = gpiod_set_value_cansleep(b->pon, 0);
	if (!ret)
		b->powered = false;
	return ret;
}

static int floral_pre(struct floral_power *b)
{
	int ret, val;

	if (!b)
		return 0;
	if (b->powered)
		return -EBUSY;
	val = gpiod_get_value_cansleep(b->ready);
	if (val)
		return val < 0 ? val : -EBUSY;
	ret = gpiod_direction_output(b->patch, 0);
	if (ret)
		return ret;
	ret = gpiod_direction_output(b->pon, 1);
	if (ret)
		return ret;
	b->powered = true;
	msleep(2);
	ret = read_poll_timeout(gpiod_get_value_cansleep, val, val != 0,
				100, 15000, false, b->ready);
	if (ret || val < 0)
		return ret ?: val;
	ret = abc_prepare(&b->io, b->id);
	if (ret)
		return ret;
	ret = clk_prepare_enable(b->ref);
	if (!ret)
		b->clocked = true;
	return ret;
}

static int floral_post(struct floral_power *b)
{
	int ret, val;

	if (!b)
		return 0;
	ret = abc_pgood(&b->io, 1);
	if (ret)
		return ret;
	ret = read_poll_timeout(floral_rd, val, val < 0 || (val & 1),
				100, 100000, false, b->io.ctx, 0x38);
	return val < 0 ? val : ret;
}
