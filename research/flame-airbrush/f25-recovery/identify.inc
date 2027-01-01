// SPDX-License-Identifier: GPL-2.0-only
/* Single explicit experiment, separate from the cold enumeration profile. */
#include <linux/i2c.h>
#include <linux/capability.h>
#include <linux/cred.h>
static DEFINE_MUTEX(ab_id_lock);
static int ab_last_id = -ENODATA;
static bool ab_attempted;

static int ab_measure_id(struct i2c_client *c, struct gpio_desc *pon,
			 struct gpio_desc *ready)
{
	int ret, first, second, val, off;

	ret = gpiod_get_value_cansleep(ready);
	if (ret)
		return ret < 0 ? ret : -EBUSY;
	ret = gpiod_get_value_cansleep(pon);
	if (ret)
		return ret < 0 ? ret : -EBUSY;
	ret = gpiod_direction_output(pon, 1);
	if (ret)
		return ret;
	msleep(2);
	ret = read_poll_timeout(gpiod_get_value_cansleep, val, val != 0,
				100, 15000, false, ready);
	if (ret || val < 0) {
		ret = ret ?: val;
		goto down;
	}
	first = i2c_smbus_read_byte_data(c, 0);
	if (first < 0) {
		ret = first;
		goto down;
	}
	usleep_range(200, 300);
	second = i2c_smbus_read_byte_data(c, 0);
	ret = second < 0 ? second : first != second ? -EIO : first;
	if (gpiod_get_value_cansleep(ready) != 1)
		ret = -EIO;
down:
	off = gpiod_set_value_cansleep(pon, 0);
	if (off)
		return off;
	off = read_poll_timeout(gpiod_get_value_cansleep, val, val <= 0,
				100, 15000, false, ready);
	return off || val < 0 ? -EIO : ret;
}

static int ab_identity(struct device_node *np)
{
	struct device_node *bus;
	struct i2c_adapter *adap;
	struct i2c_client *c;
	struct gpio_desc *ready, *pon;
	int ret;

	bus = of_find_node_by_path("/soc@0/geniqup@cc0000/i2c@c84000");
	if (!bus)
		return -ENODEV;
	adap = of_get_i2c_adapter_by_node(bus);
	of_node_put(bus);
	if (!adap)
		return -ENODEV;
	c = i2c_new_dummy_device(adap, 0x66);
	i2c_put_adapter(adap);
	if (IS_ERR(c))
		return PTR_ERR(c);
	ready = fwnode_gpiod_get_index(of_fwnode_handle(np), "ab-pmic-ready",
				       0, GPIOD_IN, "abc-id-ready");
	if (IS_ERR(ready)) {
		ret = PTR_ERR(ready);
		goto out;
	}
	pon = fwnode_gpiod_get_index(of_fwnode_handle(np), "ab-pon", 0,
				     GPIOD_ASIS, "abc-id-pon");
	if (IS_ERR(pon))
		ret = PTR_ERR(pon);
	else {
		ret = ab_measure_id(c, pon, ready);
		gpiod_put(pon);
	}
	gpiod_put(ready);
out:
	i2c_unregister_device(c);
	return ret;
}

static ssize_t identify_store(struct device_driver *driver, const char *buf, size_t count)
{
	struct device_node *np;
	int ret = -ENODEV;

	if (!uid_eq(current_euid(), GLOBAL_ROOT_UID) || !capable(CAP_SYS_ADMIN))
		return -EPERM;
	if (!sysfs_streq(buf, "identify-pmic-once"))
		return -EINVAL;
	if (!mutex_trylock(&ab_id_lock))
		return -EBUSY;
	if (ab_attempted) {
		ret = -EALREADY;
		goto out;
	}
	np = of_find_node_by_path("/soc@0/pcie@1c08000");
	if (np && of_device_is_compatible(of_root, "google,floral-sm8150") &&
	    of_device_is_compatible(np, "qcom,pcie-sm8150") &&
	    of_property_read_bool(np, "google,abc-manual-id") &&
	    of_property_match_string(np, "status", "disabled") == 0) {
		ab_attempted = true;
		ab_last_id = ab_identity(np);
		ret = ab_last_id;
	}
	of_node_put(np);
out:
	mutex_unlock(&ab_id_lock);
	if (ret < 0)
		return ret;
	return count;
}
static DRIVER_ATTR_WO(identify);

static ssize_t pmic_result_show(struct device_driver *driver, char *buf)
{
	int val;

	mutex_lock(&ab_id_lock);
	val = ab_last_id;
	mutex_unlock(&ab_id_lock);
	if (val < 0)
		return sysfs_emit(buf, "unverified %d\n", val);
	return sysfs_emit(buf, "observed 0x%02x\n", val);
}
static DRIVER_ATTR_RO(pmic_result);
static struct attribute *ab_id_attrs[] = {
	&driver_attr_identify.attr, &driver_attr_pmic_result.attr, NULL
};
ATTRIBUTE_GROUPS(ab_id);
