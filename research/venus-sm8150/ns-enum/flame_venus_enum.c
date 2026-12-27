// SPDX-License-Identifier: GPL-2.0-only
#define pr_fmt(fmt) "flame-venus-enum: " fmt

#include <linux/device.h>
#include <linux/iommu.h>
#include <linux/module.h>
#include <linux/notifier.h>
#include <linux/of.h>
#include <linux/of_platform.h>
#include <linux/platform_device.h>
#include <linux/string.h>
#include <dt-bindings/arm/qcom,ids.h>

#define VENUS_PATH "/soc@0/video-codec@aa00000"

static bool enumerate;
module_param_named(ns_only, enumerate, bool, 0400);
MODULE_PARM_DESC(ns_only, "Explicit one-shot platform enumeration on the B DTB");

static struct of_changeset changes;
static struct device_node *target;

/* Permanent, like the live status property. No module exit or hot removal. */
static __be32 ns_cells[3];
static struct property ns_prop = {
	.name = "iommus",
	.length = sizeof(ns_cells),
	.value = ns_cells,
};
static bool ns_ready;
module_param(ns_ready, bool, 0400);
MODULE_PARM_DESC(ns_ready, "One validated non-secure Venus stream specifier");

static void report_group(struct device *dev, const char *step)
{
	struct iommu_group *group = iommu_group_get(dev);

	pr_info("%s device=%s group=%d\n", step, dev_name(dev),
		group ? iommu_group_id(group) : -1);
	if (group)
		iommu_group_put(group);
}

static int observe(struct notifier_block *nb, unsigned long action, void *arg)
{
	struct device *dev = arg;

	if (action == BUS_NOTIFY_ADD_DEVICE && dev->of_node == target)
		report_group(dev, nb->priority > 0 ? "D1 bus-add" : "D2 bus-add");
	return NOTIFY_DONE;
}

/* Observe either side of the default-priority IOMMU bus notifier. */
static struct notifier_block before = { .notifier_call = observe, .priority = 1 };
static struct notifier_block after = { .notifier_call = observe, .priority = -1 };

static bool match_board(void)
{
	struct device_node *root = of_find_node_by_path("/");
	u32 ids[2];
	bool match;

	if (!root)
		return false;
	match = of_device_is_compatible(root, "google,floral-sm8150") &&
		of_property_match_string(root, "model", "Google Pixel 4") == 0 &&
		!of_property_read_u32_array(root, "qcom,msm-id", ids, 2) &&
		ids[0] == QCOM_ID_SM8150 && ids[1] == 0x00020000;
	of_node_put(root);
	return match;
}

static bool match_node(struct device_node *np)
{
	static const u32 ids[][2] = {
		{ 0x2300, 0x60 }, { 0x2304, 0x60 },
		{ 0x2301, 0x04 }, { 0x2303, 0x20 },
	};
	struct of_phandle_args spec;
	struct device_node *smmu;
	unsigned int i;
	bool valid = false;

	if (!of_device_is_compatible(np, "qcom,sm8150-venus") ||
	    of_property_match_string(np, "status", "disabled") != 0 ||
	    of_count_phandle_with_args(np, "iommus", "#iommu-cells") != (int)ARRAY_SIZE(ids))
		return false;

	smmu = of_find_node_by_path("/soc@0/iommu@15000000");
	if (!smmu)
		return false;
	if (of_property_read_bool(smmu, "qcom,skip-init"))
		goto out;
	for (i = 0; i < ARRAY_SIZE(ids); i++) {
		bool ok;

		if (of_parse_phandle_with_args(np, "iommus", "#iommu-cells", i, &spec))
			goto out;
		ok = spec.np == smmu && spec.args_count == 2 &&
			spec.args[0] == ids[i][0] && spec.args[1] == ids[i][1];
		of_node_put(spec.np);
		if (!ok)
			goto out;
	}
	/* Keep only the validated first tuple, including its original phandle. */
	{
		int len;
		const void *cells = of_get_property(np, "iommus", &len);

		if (!cells || len != (int)(ARRAY_SIZE(ids) * sizeof(ns_cells)))
			goto out;
		memcpy(ns_cells, cells, sizeof(ns_cells));
	}
	valid = true;
out:
	of_node_put(smmu);
	return valid;
}

static int __init flame_enum_init(void)
{
	struct platform_device *pdev;
	int ret;

	if (!enumerate || !match_board())
		return -ENODEV;
	target = of_find_node_by_path(VENUS_PATH);
	if (!target)
		return -ENODEV;
	ret = -EINVAL;
	if (!match_node(target))
		goto put;
	pdev = of_find_device_by_node(target);
	if (pdev) {
		platform_device_put(pdev);
		ret = -EBUSY;
		goto put;
	}

	of_changeset_init(&changes);
	/* Both changes are applied before OF notifies the platform bus. */
	ret = of_changeset_update_property(&changes, target, &ns_prop);
	if (ret)
		goto destroy;
	ret = bus_register_notifier(&platform_bus_type, &before);
	if (ret)
		goto destroy;
	ret = bus_register_notifier(&platform_bus_type, &after);
	if (ret)
		goto unregister_before;
	ret = of_changeset_update_prop_string(&changes, target, "status", "okay");
	if (ret) {
		bus_unregister_notifier(&platform_bus_type, &after);
		goto unregister_before;
	}

	pr_info("D0 applying NS-only iommus and status\n");
	ret = of_changeset_apply(&changes);
	pr_info("D3 apply=%d available=%d\n", ret, of_device_is_available(target));
	bus_unregister_notifier(&platform_bus_type, &after);
	bus_unregister_notifier(&platform_bus_type, &before);
	pdev = of_find_device_by_node(target);
	if (pdev) {
		struct iommu_fwspec *fw = dev_iommu_fwspec_get(&pdev->dev);

		report_group(&pdev->dev, "D4 lookup");
		/* arm_smmu_of_xlate packs the mask above the stream ID. */
		ns_ready = !ret && of_device_is_available(target) && fw &&
			   fw->num_ids == 1 && fw->ids[0] == ((0x60U << 16) | 0x2300U);
		pr_info("NS fwspec count=%u first=%#x ready=%d\n",
			fw ? fw->num_ids : 0, fw && fw->num_ids ? fw->ids[0] : 0,
			ns_ready);
		platform_device_put(pdev);
	} else {
		pr_err("D4 no platform device\n");
	}
	/* Notifiers can fail after an OF update. Never retry or hot-remove
	 * the device on this boot. Keep the changeset until RAM reboot.
	 */
	if (!ns_ready)
		pr_err("incomplete enumeration; stop and reboot\n");
	of_node_put(target);
	return 0;

unregister_before:
	bus_unregister_notifier(&platform_bus_type, &before);
destroy:
	of_changeset_destroy(&changes);
put:
	of_node_put(target);
	return ret;
}
module_init(flame_enum_init);

MODULE_DESCRIPTION("Flame SM8150 v2 Venus non-secure stream enumeration");
MODULE_LICENSE("GPL");
