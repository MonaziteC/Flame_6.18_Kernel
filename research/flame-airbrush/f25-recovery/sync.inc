// SPDX-License-Identifier: GPL-2.0-only
/* Call on the verified physical endpoint, with an idle map, the owner lock,
 * and a kernel copy of the native wire descriptor. No ioctl is exposed. */
int flame_ab_prepare_sync(struct ab_map *out, struct ab_dram *d,
			  struct pci_dev *p, const struct ab_sync64 *req)
{
	struct dma_buf *buf;
	unsigned long long base;
	int ret;

	if (!out || out->pages || out->remote_buf || out->busy ||
	    !p || IS_ERR_OR_NULL(d) || d->dev != &p->dev)
		return -EINVAL;
	ret = ab_sync_validate(req);
	if (ret)
		return ret;
	buf = dma_buf_get(req->remote.fd);
	if (IS_ERR(buf))
		return PTR_ERR(buf);
	ret = ab_remote_resolve(d, buf, req->remote_off, req->bytes, &base);
	if (!ret)
		ret = ab_pin_ap(out, p, req->local, req->bytes, req->direction);
	if (ret) {
		dma_buf_put(buf);
		return ret;
	}
	out->remote = base;
	out->remote_buf = buf; /* unmap drops only after finished DMA */
	return 0;
}
