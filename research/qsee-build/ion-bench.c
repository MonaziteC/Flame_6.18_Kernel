// SPDX-License-Identifier: GPL-2.0-only
#include <linux/dma-mapping.h>
#include <linux/of.h>
#include <linux/of_reserved_mem.h>
#include <linux/platform_device.h>
#include "flame-ion.h"

/* Only built into the isolated QEMU kernel. No SCM, QSEECom or key requests. */
static int ion_bench_probe(struct platform_device *pdev)
{
    struct device *dev = &pdev->dev;
    int ret;
    if (!of_machine_is_compatible("linux,dummy-virt") ||
        !of_property_present(of_root, "flame-virt-test"))
        return -ENODEV;
    ret = dma_set_mask_and_coherent(dev, DMA_BIT_MASK(32));
    if (!ret)
        ret = of_reserved_mem_device_init_by_idx(dev,dev->of_node,0);
    if (!ret)
        ret = flame_ion_register(dev);
    if (ret)
        return dev_err_probe(dev,ret,"ION fixture failed\n");
    dev_info(dev,"FLAME_ION_VM_READY\n");
    return 0;
}
static const struct of_device_id matches[] = {
    { .compatible="test,flame-ion" }, {}
};
static struct platform_driver ion_bench = {
    .driver = { .name="flame-ion-bench", .of_match_table=matches, .suppress_bind_attrs=true },
    .probe=ion_bench_probe,
};
builtin_platform_driver(ion_bench);
