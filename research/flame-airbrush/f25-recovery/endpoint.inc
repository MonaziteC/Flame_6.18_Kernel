// SPDX-License-Identifier: GPL-2.0-only
#include <linux/iommu.h>
#include <linux/gpio/consumer.h>
#include <linux/iopoll.h>

struct ab_endpoint {
	struct ab_engine dma;
	spinlock_t lock;
	int rd, wr;
};

static int ab_endpoint_probe(struct pci_dev *p, const struct pci_device_id *id)
{
	struct pci_host_bridge *host = pci_find_host_bridge(p->bus);
	struct iommu_domain *domain = iommu_get_domain_for_dev(&p->dev);
	struct ab_endpoint *ep;
	struct gpio_desc *ready;
	void __iomem *bar;
	struct device_node *np;
	int ret, val;

	/* Only the direct 01:00.0 endpoint on the opted-in Floral root. */
	if (!host || !host->dev.parent || pci_domain_nr(p->bus) != 1 ||
	    p->bus->number != 1 || p->devfn || !p->bus->parent ||
	    !pci_is_root_bus(p->bus->parent) || !pci_is_pcie(p) ||
	    !of_device_is_compatible(of_root, "google,floral-sm8150"))
		return -ENODEV;
	np = host->dev.parent->of_node;
	if (!np || !of_device_is_compatible(np, "qcom,pcie-sm8150") ||
	    !of_property_read_bool(np, "google,flame-abc-single-bar"))
		return -ENODEV;
	if (!domain || !iommu_is_dma_domain(domain))
		return -EPERM;
	if (!(pci_resource_flags(p, 0) & IORESOURCE_MEM) ||
	    (pci_resource_flags(p, 0) & IORESOURCE_UNSET) ||
	    !pci_resource_start(p, 0) || pci_resource_len(p, 0) < 0x80031c)
		return -ERANGE;
	ready = devm_fwnode_gpiod_get_index(&p->dev, of_fwnode_handle(np),
					     "ab-ready", 0, GPIOD_IN, "ab-ready");
	if (IS_ERR(ready))
		return PTR_ERR(ready);
	ret = read_poll_timeout(gpiod_get_value_cansleep, val, val != 0,
				100, 100000, false, ready);
	if (ret || val < 0)
		return ret ?: val;
	ep = devm_kzalloc(&p->dev, sizeof(*ep), GFP_KERNEL);
	if (!ep)
		return -ENOMEM;
	ret = pci_enable_device_mem(p);
	if (ret)
		return ret;
	pci_clear_master(p);
	ret = dma_set_mask_and_coherent(&p->dev, DMA_BIT_MASK(64));
	if (ret)
		goto disable;
	ret = pci_request_region(p, 0, "flame_abc");
	if (ret)
		goto disable;
	bar = pci_iomap(p, 0, 0x801000);
	if (!bar) {
		ret = -ENOMEM;
		goto release;
	}
	spin_lock_init(&ep->lock);
	ep->dma.dbi_lock = &ep->lock;
	ep->dma.regs = bar + 0x800000;
	ep->dma.override = bar + 0x730354;
	init_completion(&ep->dma.completion);
	ret = pci_alloc_irq_vectors(p, 32, 32, PCI_IRQ_MSI);
	if (ret < 0)
		goto unmap;
	ep->rd = pci_irq_vector(p, 15);
	ep->wr = pci_irq_vector(p, 23);
	if (ep->rd <= 0 || ep->wr <= 0 || ep->rd == ep->wr) {
		ret = -ENXIO;
		goto vectors;
	}
	ep->dma.owner_dev = &p->dev;
	ep->dma.rd_irq = ep->rd;
	ep->dma.wr_irq = ep->wr;
	ret = request_irq(ep->rd, flame_ab_irq, 0, "flame-abc-rd", &ep->dma);
	if (ret)
		goto vectors;
	ret = request_irq(ep->wr, flame_ab_irq, 0, "flame-abc-wr", &ep->dma);
	if (ret)
		goto rd;
	pci_set_drvdata(p, ep);
	dev_info(&p->dev, "ABC endpoint ready, BAR0 and MSI allocated, DMA inactive\n");
	return 0;
rd:
	free_irq(ep->rd, &ep->dma);
vectors:
	pci_free_irq_vectors(p);
unmap:
	pci_iounmap(p, bar);
release:
	pci_release_region(p, 0);
disable:
	pci_disable_device(p);
	return ret;
}

static void ab_endpoint_remove(struct pci_dev *p)
{
	struct ab_endpoint *ep = pci_get_drvdata(p);

	pci_clear_master(p);
	free_irq(ep->wr, &ep->dma);
	free_irq(ep->rd, &ep->dma);
	pci_free_irq_vectors(p);
	pci_iounmap(p, ep->dma.regs - 0x800000);
	pci_release_region(p, 0);
	pci_disable_device(p);
}

static const struct pci_device_id ab_endpoint_ids[] = {
	{ PCI_DEVICE(0x1ae0, 0xabcd) }, {}
};
MODULE_DEVICE_TABLE(pci, ab_endpoint_ids);
#include "identify.inc"
static struct pci_driver ab_driver = {
	.groups = ab_id_groups,
	.name = "flame_abc",
	.id_table = ab_endpoint_ids,
	.probe = ab_endpoint_probe,
	.remove = ab_endpoint_remove,
};
/* Built-in probe must precede the QCOM platform driver's device_initcall. */
static int __init ab_register(void)
{
	return pci_register_driver(&ab_driver);
}
subsys_initcall(ab_register);

static void __exit ab_unregister(void)
{
	pci_unregister_driver(&ab_driver);
}
module_exit(ab_unregister);
