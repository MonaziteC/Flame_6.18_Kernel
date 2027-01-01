// SPDX-License-Identifier: GPL-2.0-only
#define pr_fmt(fmt) "flame-venus-gate: " fmt
#include <linux/device.h>
#include <linux/flame-abc-lease.h>
#include <linux/iommu.h>
#include <linux/module.h>
#include <linux/of.h>
#include <linux/of_address.h>
#include <linux/of_irq.h>
#include <linux/of_platform.h>
#include <linux/of_reserved_mem.h>
#include <linux/platform_device.h>
#include <linux/string.h>
#include <dt-bindings/arm/qcom,ids.h>

#define SOC "/soc@0"
#define STAGE SOC "/flame-venus-stage"
#define SMMU SOC "/iommu@15000000"
#define INTC SOC "/interrupt-controller@17a00000"
#define FW "/reserved-memory/memory@99000000"
#define LOW "/reserved-memory/flame-venus-iova-low"
#define HIGH "/reserved-memory/flame-venus-iova-high"
#define DEVNAME "aa00000.video-codec"
#define GCC SOC "/clock-controller@100000"
#define VIDEO SOC "/clock-controller@ab00000"
#define RPMH SOC "/rsc@18200000/power-controller"
#ifdef FLAME_VENUS_DIRECT
#if !IS_ENABLED(CONFIG_OF_DYNAMIC)
#error "Direct disabled-node gate requires matched experimental CONFIG_OF_DYNAMIC"
#endif
#define TARGET SOC "/video-codec@aa00000"
static struct of_changeset changes; /* permanent until RAM reboot */
#else
#define TARGET STAGE "/video-codec@aa00000"
#endif

static bool enumerate;
module_param(enumerate, bool, 0444);
/* Future public boot supervisor needs proof of the actual final branch.
 * No set callback: result cannot be supplied at insmod or written later. */
enum flame_gate_result { FLAME_GATE_INITIAL, FLAME_GATE_READY, FLAME_GATE_FAILED };
static enum flame_gate_result gate_result;
static int gate_result_get(char *buf, const struct kernel_param *kp)
{
	(void)kp;
	switch (smp_load_acquire(&gate_result)) {
	case FLAME_GATE_READY: return scnprintf(buf, PAGE_SIZE, "GREADY\n");
	case FLAME_GATE_FAILED: return scnprintf(buf, PAGE_SIZE, "GFAIL_STOP\n");
	default: return scnprintf(buf, PAGE_SIZE, "INITIAL\n");
	}
}
static const struct kernel_param_ops gate_result_ops = { .get = gate_result_get };
module_param_cb(result, &gate_result_ops, NULL, 0444);

MODULE_PARM_DESC(enumerate, "Single explicitly requested Flame Venus enumeration (no firmware)");

static bool text_eq(struct device_node *np, const char *prop, const char *want)
{
	const char *s;

	return !of_property_read_string(np, prop, &s) &&
	       of_property_count_strings(np, prop) == 1 && !strcmp(s, want);
}

static bool path_eq(struct device_node *np, const char *path)
{
	struct device_node *expected = of_find_node_by_path(path);
	bool same = expected && expected == np;

	of_node_put(expected);
	return same;
}

static bool board_ok(void)
{
	struct device_node *np = of_find_node_by_path("/");
	u32 msm[2], board[2];
	bool valid;

	if (!np)
		return false;
	valid = text_eq(np, "model", "Google Pixel 4") &&
		of_device_is_compatible(np, "google,floral-sm8150") &&
		of_property_count_u32_elems(np, "qcom,msm-id") == 2 &&
		!of_property_read_u32_array(np, "qcom,msm-id", msm, 2) &&
		msm[0] == QCOM_ID_SM8150 && msm[1] == 0x20000 &&
		of_property_count_u32_elems(np, "qcom,board-id") == 2 &&
		!of_property_read_u32_array(np, "qcom,board-id", board, 2) &&
		board[0] == 0x61e05 && board[1] == 0;
	of_node_put(np);
	return valid;
}

static bool reserved_iova_ok(struct device_node *np, struct device_node *target,
			     u32 start, u32 len)
{
	u32 vals[5];

	return !of_property_present(np, "reg") &&
	       of_property_count_u32_elems(np, "iommu-addresses") == 5 &&
	       !of_property_read_u32_array(np, "iommu-addresses", vals, 5) &&
	       vals[0] == target->phandle && vals[1] == 0 &&
	       vals[2] == start && vals[3] == 0 && vals[4] == len;
}

static bool memory_ok(struct device_node *np)
{
	struct device_node *fw = NULL, *lo = NULL, *hi = NULL;
	struct reserved_mem *rmem;
	bool valid = false;

	if (of_count_phandle_with_args(np, "memory-region", NULL) != 3)
		return false;
	fw = of_parse_phandle(np, "memory-region", 0);
	lo = of_parse_phandle(np, "memory-region", 1);
	hi = of_parse_phandle(np, "memory-region", 2);
	if (!fw || !lo || !hi || !path_eq(fw, FW) || !path_eq(lo, LOW) ||
	    !path_eq(hi, HIGH) || !of_property_present(fw, "no-map") ||
	    !reserved_iova_ok(lo, np, 0, 0x25800000) ||
	    !reserved_iova_ok(hi, np, 0xe0000000, 0x20000000))
		goto out;
	rmem = of_reserved_mem_lookup(fw);
	valid = rmem && rmem->base == 0x99000000 && rmem->size == 0x500000;
out:
	of_node_put(hi);
	of_node_put(lo);
	of_node_put(fw);
	return valid;
}

static bool parent_ok(struct device_node *np)
{
	struct device_node *parent = of_get_parent(np);
	bool valid;
#ifndef FLAME_VENUS_DIRECT
	int ranges, dma_ranges;
	u32 na, ns;

	valid = parent && path_eq(parent, STAGE) &&
		of_device_is_compatible(parent, "simple-bus") &&
		text_eq(parent, "status", "disabled") &&
		!of_device_is_available(parent) &&
		of_find_property(parent, "ranges", &ranges) && !ranges &&
		of_find_property(parent, "dma-ranges", &dma_ranges) && !dma_ranges &&
		!of_property_read_u32(parent, "#address-cells", &na) && na == 2 &&
		!of_property_read_u32(parent, "#size-cells", &ns) && ns == 2;
#else
	valid = parent && path_eq(parent, SOC);
#endif
	of_node_put(parent);
	return valid;
}

struct resource_arg {
	const char *path;
	unsigned int count;
	u32 a, b;
};

static bool specs_ok(struct device_node *np, const char *prop,
		     const char *n_cells, const struct resource_arg *want,
		     size_t count)
{
	size_t i;

	if (of_count_phandle_with_args(np, prop, n_cells) != count)
		return false;
	for (i = 0; i < count; i++) {
		struct of_phandle_args spec;
		bool valid;

		if (of_parse_phandle_with_args(np, prop, n_cells, i, &spec))
			return false;
		valid = path_eq(spec.np, want[i].path) &&
			spec.args_count == want[i].count &&
			spec.args[0] == want[i].a &&
			(want[i].count < 2 || spec.args[1] == want[i].b);
		of_node_put(spec.np);
		if (!valid)
			return false;
	}
	return true;
}

static bool names_ok(struct device_node *np, const char *prop,
		     const char *const *want, size_t count)
{
	size_t i;

	if (of_property_count_strings(np, prop) != count)
		return false;
	for (i = 0; i < count; i++)
		if (of_property_match_string(np, prop, want[i]) != i)
			return false;
	return true;
}

static bool resources_ok(struct device_node *np)
{
	static const struct resource_arg clocks[] = {
		{ GCC, 1, 195 }, { GCC, 1, 193 }, { GCC, 1, 194 },
		{ VIDEO, 1, 4 }, { VIDEO, 1, 2 }, { VIDEO, 1, 3 }, { VIDEO, 1, 0 },
	};
	static const struct resource_arg resets[] = {
		{ GCC, 1, 29 }, { VIDEO, 1, 0 }, { GCC, 1, 30 }, { GCC, 1, 31 },
	};
	static const struct resource_arg power[] = {
		{ VIDEO, 1, 0 }, { VIDEO, 1, 1 }, { VIDEO, 1, 2 }, { RPMH, 1, 9 },
	};
	static const struct resource_arg icc[] = {
		{ SOC "/interconnect@1740000", 2, 7, 0 },
		{ SOC "/interconnect@163a000", 2, 1, 0 },
		{ SOC "/interconnect@9680000", 2, 0, 0 },
		{ SOC "/interconnect@1500000", 2, 50, 0 },
	};
	static const char *const clk_names[] = {
		"iface", "vcodec0_bus", "cvp_bus", "core",
		"vcodec0_core", "cvp_core", "bus",
	};
	static const char *const rst_names[] = { "bus", "core", "vcodec0", "cvp" };
	static const char *const pd_names[] = { "venus", "vcodec0", "cvp", "mmcx" };
	static const char *const icc_names[] = { "video-mem", "cpu-cfg" };

	return names_ok(np, "clock-names", clk_names, ARRAY_SIZE(clk_names)) &&
	       names_ok(np, "reset-names", rst_names, ARRAY_SIZE(rst_names)) &&
	       names_ok(np, "power-domain-names", pd_names, ARRAY_SIZE(pd_names)) &&
	       names_ok(np, "interconnect-names", icc_names, ARRAY_SIZE(icc_names)) &&
	       specs_ok(np, "clocks", "#clock-cells", clocks, ARRAY_SIZE(clocks)) &&
	       specs_ok(np, "resets", "#reset-cells", resets, ARRAY_SIZE(resets)) &&
	       specs_ok(np, "power-domains", "#power-domain-cells", power, ARRAY_SIZE(power)) &&
	       specs_ok(np, "interconnects", "#interconnect-cells", icc, ARRAY_SIZE(icc));
}

static bool target_ok(struct device_node *np)
{
	struct of_phandle_args spec;
	struct resource res;
	struct device_node *dec = NULL, *opp = NULL, *n;
	unsigned int count = 0;
	bool valid;

	if (!parent_ok(np) || !text_eq(np, "compatible", "qcom,sm8150-venus") ||
	    !text_eq(np, "firmware-name", "venus.mdt") ||
#ifdef FLAME_VENUS_DIRECT
	    !text_eq(np, "status", "disabled") || of_device_is_available(np) ||
#else
	    !text_eq(np, "status", "okay") || !of_device_is_available(np) ||
#endif
	    of_address_to_resource(np, 0, &res) || res.start != 0xaa00000 ||
	    resource_size(&res) != 0x100000 || of_irq_count(np) != 1 ||
	    of_irq_parse_one(np, 0, &spec))
		return false;
	valid = path_eq(spec.np, INTC) && spec.args_count == 3 &&
		spec.args[0] == 0 && spec.args[1] == 174 && spec.args[2] == 4;
	of_node_put(spec.np);
	if (!valid ||
	    of_count_phandle_with_args(np, "iommus", "#iommu-cells") != 1 ||
	    of_parse_phandle_with_args(np, "iommus", "#iommu-cells", 0, &spec))
		return false;
	valid = path_eq(spec.np, SMMU) && spec.args_count == 2 &&
		spec.args[0] == 0x2300 && spec.args[1] == 0x60 &&
		!of_property_present(spec.np, "qcom,skip-init");
	of_node_put(spec.np);
	if (!valid || !memory_ok(np) || !resources_ok(np))
		return false;
	dec = of_get_child_by_name(np, "video-decoder");
	opp = of_get_child_by_name(np, "opp-table");
	for_each_child_of_node(np, n)
		count++;
	valid = count == 2 && dec && opp &&
		text_eq(dec, "compatible", "venus-decoder") &&
		of_device_is_available(dec) &&
		text_eq(opp, "compatible", "operating-points-v2");
	of_node_put(opp);
	of_node_put(dec);
	return valid;
}

static int group_member(struct device *dev, void *data)
{
	return dev == data ? 0 : -EPERM;
}

static bool domain_ok(struct platform_device *pdev)
{
	struct device *dev = &pdev->dev;
	struct iommu_group *group = iommu_group_get(dev);
	struct iommu_domain *domain;
	struct iommu_fwspec *fwspec;
	struct device_node *smmu;
	struct iommu_resv_region *r;
	LIST_HEAD(regions);
	bool lo = false, hi = false, valid = false;

	if (!group)
		return false;
	domain = iommu_get_domain_for_dev(dev);
	pr_info("post device=%s group=%d domain_type=%u\n",
		dev_name(dev), iommu_group_id(group), domain ? domain->type : 0);
	if (!domain || domain->type != IOMMU_DOMAIN_DMA ||
	    !domain->geometry.force_aperture ||
	    domain->geometry.aperture_start > 0x25800000 ||
	    domain->geometry.aperture_end < 0xdfffffff ||
	    iommu_group_for_each_dev(group, dev, group_member))
		goto out;
	/*
	 * Read-only diagnostic of the pinned ARM SMMU backend: actual fwspec
	 * packs ID bits 15:0 and mask bits 31:16 in arm_smmu_of_xlate().
	 * Not a generic IOMMU consumer API; fail closed on any mismatch.
	 */
	fwspec = dev_iommu_fwspec_get(dev);
	smmu = of_find_node_by_path(SMMU);
	valid = fwspec && smmu && fwspec->iommu_fwnode == of_fwnode_handle(smmu) &&
		fwspec->num_ids == 1 && fwspec->ids[0] == 0x00602300;
	of_node_put(smmu);
	if (!valid)
		goto out;
	valid = false;
	pr_info("NS fwspec=0x%08x aperture=%#llx..%#llx\n", fwspec->ids[0],
		(unsigned long long)domain->geometry.aperture_start,
		(unsigned long long)domain->geometry.aperture_end);
	iommu_get_resv_regions(dev, &regions);
	list_for_each_entry(r, &regions, list) {
		if (r->type != IOMMU_RESV_RESERVED)
			continue;
		if (r->start == 0 && r->length == 0x25800000)
			lo = true;
		if (r->start == 0xe0000000 && r->length == 0x20000000)
			hi = true;
	}
	iommu_put_resv_regions(dev, &regions);
	valid = lo && hi;
out:
	iommu_group_put(group);
	return valid;
}

static int __init flame_gate_init(void)
{
	struct device_node *np, *soc;
	struct platform_device *pdev, *parent;
	bool created_ref = false;
	int token = 0;
	int ret = -EINVAL;

	if (!enumerate || !board_ok() || driver_find("qcom-venus", &platform_bus_type))
		return -EPERM;
	np = of_find_node_by_path(TARGET);
	if (!np)
		return -ENODEV;
	if (!target_ok(np))
		goto out_np;
	soc = of_find_node_by_path(SOC);
	parent = soc ? of_find_device_by_node(soc) : NULL;
	of_node_put(soc);
	if (!parent)
		goto out_np;
	pdev = of_find_device_by_node(np);
	if (pdev) {
		platform_device_put(pdev);
		ret = -EEXIST;
		goto out_parent;
	}
	/* Same-boot admission, after all identity/resource checks and before
	 * any actual G0/OF side effect. The claim remains spent on failure. */
	ret = flame_abc_venus_claim_once();
	if (ret) goto out_parent;
	token = flame_abc_venus_operation_begin();
	if (token < 0) { ret=token; goto out_parent; }
	pr_info("G0 explicit enumeration only; no PAS/MMIO/firmware\n");
#ifdef FLAME_VENUS_DIRECT
	of_changeset_init(&changes);
	ret = of_changeset_update_prop_string(&changes, np, "status", "okay");
	if (ret) {
		of_changeset_destroy(&changes);
		goto out_parent;
	}
	ret = of_changeset_apply(&changes);
	pdev = of_find_device_by_node(np);
	created_ref = !!pdev;
	if (ret)
		pr_err("changeset apply failed: %d\n", ret);
#else
	/* Standard OF creation API, actual Linux parent is the populated soc. */
	pdev = of_platform_device_create(np, NULL, &parent->dev);
	ret = pdev ? 0 : -ENODEV;
#endif
	/*
	 * Once attempted, keep this module resident. Never retry or hot-remove
	 * a partially registered platform device (including IOMMU side effects).
	 */
	if (ret || !pdev || pdev->dev.parent != &parent->dev ||
	    strcmp(dev_name(&pdev->dev), DEVNAME) || pdev->dev.driver ||
	    driver_find("qcom-venus", &platform_bus_type) ||
	    !domain_ok(pdev)) {
		smp_store_release(&gate_result, FLAME_GATE_FAILED);
		pr_err("GFAIL_STOP: do not load Venus modules; RAM reboot required\n");
	} else {
		smp_store_release(&gate_result, FLAME_GATE_READY);
		pr_info("GREADY: unbound NS device, exact reserved IOVA ranges, strict DMA group\n");
	}
	if (created_ref)
		platform_device_put(pdev);
	ret = 0;
out_parent:
	flame_abc_venus_operation_end(token);
	platform_device_put(parent);
out_np:
	of_node_put(np);
	return ret;
}
module_init(flame_gate_init);
/* Deliberately no module_exit/alias. Explicit RAM experiment only. */
MODULE_DESCRIPTION("Flame Venus one-shot late NS enumeration; no firmware");
MODULE_LICENSE("GPL");
