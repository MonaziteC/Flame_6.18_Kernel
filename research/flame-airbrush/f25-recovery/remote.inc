// SPDX-License-Identifier: GPL-2.0-only
/* Opaque endpoint DRAM, NOT a DMA heap for other devices. A reserved and
 * actually trained bank and device lifetime are supplied by the board owner.
 * The caller holds its pool reference until all operations have stopped. */
struct ab_dram {
	struct kref refs;
	struct device *dev;
	struct gen_pool *pool;
};

struct ab_remote {
	struct ab_dram *owner;
	unsigned long base;
	size_t n;
};
static void ab_dram_free(struct kref *ref)
{
	struct ab_dram *d = container_of(ref, struct ab_dram, refs);

	gen_pool_destroy(d->pool);
	put_device(d->dev);
	kfree(d);
}

void flame_ab_dram_put(struct ab_dram *d)
{
	kref_put(&d->refs, ab_dram_free);
}

/* Internal, not called at probe. Board owner must prove DRAM PHY training,
 * allocation carveout and exclusive power/link ownership before creation. */
struct ab_dram *flame_ab_dram_new(struct device *dev, unsigned long base, size_t len)
{
	struct ab_dram *d;
	int ret;

	if (!dev || !base || !len || !PAGE_ALIGNED(base | len) ||
	    len > ULONG_MAX - base || (len >> PAGE_SHIFT) > INT_MAX)
		return ERR_PTR(-EINVAL);
	d = kzalloc(sizeof(*d), GFP_KERNEL);
	if (!d)
		return ERR_PTR(-ENOMEM);
	d->pool = gen_pool_create(PAGE_SHIFT, -1);
	if (!d->pool) {
		kfree(d);
		return ERR_PTR(-ENOMEM);
	}
	ret = gen_pool_add(d->pool, base, len, -1);
	if (ret) {
		gen_pool_destroy(d->pool);
		kfree(d);
		return ERR_PTR(ret);
	}
	d->dev = get_device(dev);
	kref_init(&d->refs);
	return d;
}

static int ab_no_attach(struct dma_buf *b, struct dma_buf_attachment *a)
{
	return -EOPNOTSUPP;
}

static struct sg_table *ab_no_map(struct dma_buf_attachment *a,
				  enum dma_data_direction dir)
{
	return ERR_PTR(-EOPNOTSUPP);
}

static void ab_no_unmap(struct dma_buf_attachment *a, struct sg_table *sg,
			enum dma_data_direction dir) { }

static void ab_remote_release(struct dma_buf *buf)
{
	struct ab_remote *r = buf->priv;

	gen_pool_free(r->owner->pool, r->base, r->n);
	flame_ab_dram_put(r->owner);
	kfree(r);
}

static const struct dma_buf_ops ab_remote_ops = {
	.attach = ab_no_attach, .map_dma_buf = ab_no_map,
	.unmap_dma_buf = ab_no_unmap, .release = ab_remote_release,
};

/* Contiguous backing only. No userspace alloc ioctl, mmap, CPU map, bogus
 * struct page, arbitrary physical address or cross-device attachment. */
struct dma_buf *flame_ab_remote_alloc(struct ab_dram *d, size_t n)
{
	DEFINE_DMA_BUF_EXPORT_INFO(info);
	struct ab_remote *r;
	struct dma_buf *buf;

	if (IS_ERR_OR_NULL(d) || !n || n > INT_MAX)
		return ERR_PTR(-EINVAL);
	r = kzalloc(sizeof(*r), GFP_KERNEL);
	if (!r)
		return ERR_PTR(-ENOMEM);
	r->base = gen_pool_alloc(d->pool, n);
	if (!r->base) {
		kfree(r);
		return ERR_PTR(-ENOSPC);
	}
	r->n = n;
	r->owner = d;
	kref_get(&d->refs);
	info.ops = &ab_remote_ops;
	info.size = n;
	info.flags = O_RDWR;
	info.priv = r;
	buf = dma_buf_export(&info);
	if (IS_ERR(buf)) {
		gen_pool_free(d->pool, r->base, n);
		flame_ab_dram_put(d);
		kfree(r);
	}
	return buf;
}

static int ab_remote_resolve(struct ab_dram *d, struct dma_buf *buf,
			     unsigned long long off, unsigned long long n,
			     unsigned long long *base)
{
	struct ab_remote *r;

	if (buf->ops != &ab_remote_ops)
		return -EXDEV;
	r = buf->priv;
	if (!r || r->owner != d)
		return -EXDEV;
	return ab_remote_window(r->base, r->n, off, n, base);
}
