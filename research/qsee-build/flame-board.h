// SPDX-License-Identifier: GPL-2.0-only
#include <linux/firmware/qcom/qcom_scm.h>
#include <linux/of_address.h>
#include <linux/iommu.h>
#include <linux/dma-map-ops.h>

#include "flame-ion.h"
extern bool flame_is_system_buffer(const struct dma_buf *buf);

static int flame_board_ready(struct platform_device *pdev)
{
    struct device_node *np = pdev->dev.of_node;
    struct device_node *pool;
    struct resource res;
    const char *model;
    bool valid;

    if (!np || !of_machine_is_compatible("google,floral-sm8150") ||
        of_property_read_string(of_root, "model", &model) ||
        strcmp(model, "Google Pixel 4") ||
        !of_device_is_compatible(np, "google,flame-qseecom") ||
        !of_property_read_bool(np, "qcom,appsbl-qseecom-support") ||
        of_property_present(np, "qseecom_ta_mem") ||
        of_property_present(np, "qseecom_mem") ||
        of_property_present(np, "user_contig_mem") ||
        of_property_present(np, "iommus") || device_iommu_mapped(&pdev->dev) ||
        of_property_count_u32_elems(np, "memory-region") != 2)
        return -ENODEV;
    pool = of_parse_phandle(np, "memory-region", 0);
    if (!pool)
        return -EINVAL;
    valid = of_device_is_available(pool) &&
        of_device_is_compatible(pool, "shared-dma-pool") &&
        of_property_read_bool(pool, "no-map") &&
        !of_property_present(pool, "reusable") &&
        !of_address_to_resource(pool, 0, &res) &&
        res.start == 0x9e800000 && resource_size(&res) == 0x01400000 &&
        of_reserved_mem_lookup(pool);
    of_node_put(pool);
    if (!valid)
        return -EINVAL;
    return qcom_scm_is_available() ? 0 : -EPROBE_DEFER;
}
