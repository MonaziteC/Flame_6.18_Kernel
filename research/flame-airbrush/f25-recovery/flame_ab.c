// SPDX-License-Identifier: GPL-2.0-only
#include <linux/delay.h>
#include <linux/mm.h>
#include <linux/sched/mm.h>
#include <linux/dma-mapping.h>
#include <linux/module.h>
#include <linux/of.h>
#include <linux/unaligned.h>
#include "flame_ab.h"

static int change(void *ptr, unsigned int i, int enable)
{
	struct ab_board *b = ptr;
	unsigned int delay = 0;
	int ret;

	if (enable)
		return regulator_enable(b->rail[i]);
	ret = regulator_disable(b->rail[i]);
	if (ret)
		return ret;
	switch (i) {
	case LDO3: usleep_range(2000, 3000); break;
	case LDO5: delay = b->ldo5_us; break;
	case LDO4: delay = b->ldo4_us; break;
	case SMPS3: usleep_range(4000, 4100); break;
	case SMPS2: delay = b->smps2_us; break;
	}
	if (delay)
		fsleep(delay);
	if (i == SMPS2)
		fsleep(b->s60_us);
	return 0;
}

/* Caller owns READY, reset, board timing profile and serialization. */
int flame_ab_on(struct ab_board *b, struct i2c_client *c, u8 expected)
{
	int i, id;

	if (!c || c->addr != 0x66 || !c->dev.of_node ||
	    !of_device_is_compatible(c->dev.of_node, "samsung,s2mpg01"))
		return -ENODEV;
	if (b->seq.held)
		return -EBUSY;
	if (!b->ldo5_us || !b->s60_us || !b->smps2_us)
		return -EINVAL;
	for (i = 0; i < AB_COUNT; i++)
		if (IS_ERR_OR_NULL(b->rail[i]))
			return -EINVAL;
	id = i2c_smbus_read_byte_data(c, 0);
	if (id < 0)
		return id;
	if (id != expected)
		return -ENODEV;
	b->seq.context = b;
	b->seq.set = change;
	id = ab_start(&b->seq);
	b->online = !id;
	return id;
}

int flame_ab_off(struct ab_board *b)
{
	b->online = false;
	return ab_stop(&b->seq);
}

static int transfer(struct spi_device *spi, u8 *tx, u8 *rx, unsigned int n)
{
	struct spi_transfer t = {
		.tx_buf = tx, .rx_buf = rx, .len = n,
		.speed_hz = min(spi->max_speed_hz, 1000000U),
		.bits_per_word = 8,
	};
	struct spi_message msg;
	int ret;

	spi_message_init_with_transfers(&msg, &t, 1);
	ret = spi_sync_locked(spi, &msg);
	return ret ?: (msg.actual_length == n ? 0 : -EIO);
}

int flame_ab_read(struct ab_board *b, struct spi_device *spi, u32 addr, u32 *out)
{
	u8 *tx, *rx;
	int i, ret;
	u32 value = 0;

	if (!b->online || b->seq.held != AB_COUNT || !spi || !spi->dev.of_node ||
	    !of_device_is_compatible(spi->dev.of_node, "abc,airbrush-spi"))
		return -ENODEV;
	if (!out || !spi->max_speed_hz || (addr & 3))
		return -EINVAL;
	tx = kzalloc(8, GFP_KERNEL);
	rx = kzalloc(8, GFP_KERNEL);
	ret = -ENOMEM;
	if (!tx || !rx)
		goto free;
	tx[3] = 2;
	put_unaligned_be32(addr, tx + 4);
	ret = spi_bus_lock(spi->controller);
	if (ret)
		goto free;
	ret = transfer(spi, tx, rx, 8);
	if (ret)
		goto unlock;
	for (i = 0; i < 1000; i++) {
		ret = transfer(spi, tx, rx, 1);
		if (ret || rx[0] == 1)
			break;
	}
	if (ret)
		goto unlock;
	if (i == 1000) {
		ret = -ETIMEDOUT;
		goto unlock;
	}
	for (i = 0; i < 4; i++) {
		ret = transfer(spi, tx, rx, 1);
		if (ret)
			goto unlock;
		value = (value << 8) | rx[0];
	}
	*out = value;
unlock:
	spi_bus_unlock(spi->controller);
free:
	kfree(rx);
	kfree(tx);
	return ret;
}
MODULE_LICENSE("GPL");
MODULE_DESCRIPTION("Flame Airbrush offline integration candidate");

MODULE_IMPORT_NS("DMA_BUF");

/* Nonzero device addresses only. Never dereference these as AP pointers. */
struct gen_pool *flame_ab_pool(unsigned long base, size_t len)
{
	struct gen_pool *pool;
	int err;

	if (!base || !len || !PAGE_ALIGNED(base | len) || len > ULONG_MAX - base ||
	    (len >> PAGE_SHIFT) > INT_MAX)
		return ERR_PTR(-EINVAL);
	pool = gen_pool_create(PAGE_SHIFT, -1);
	if (!pool)
		return ERR_PTR(-ENOMEM);
	err = gen_pool_add(pool, base, len, -1);
	if (err) {
		gen_pool_destroy(pool);
		return ERR_PTR(err);
	}
	return pool;
}

/* Caller ensures the queue has drained, and holds device and pool references. */
void flame_ab_unmap(struct ab_map *m)
{
	if (WARN_ON_ONCE(m->busy))
		return;
	if (m->pages) {
		dma_unmap_sgtable(m->dev, &m->user_sg, m->direction, 0);
		sg_free_table(&m->user_sg);
		unpin_user_pages_dirty_lock(m->pages, m->nr, m->direction == DMA_FROM_DEVICE);
		account_locked_vm(m->mm, m->nr, false);
		mmdrop(m->mm);
		kvfree(m->pages);
	} else if (m->sg)
		dma_buf_unmap_attachment_unlocked(m->attachment, m->sg, m->direction);
	if (m->attachment)
		dma_buf_detach(m->buf, m->attachment);
	if (m->buf)
		dma_buf_put(m->buf);
	if (m->remote)
		gen_pool_free(m->pool, m->remote, m->bytes);
	*m = (struct ab_map){};
}

int flame_ab_map(struct ab_map *out, struct gen_pool *pool, struct pci_dev *pci,
		 int fd, size_t bytes, enum dma_data_direction dir)
{
	struct ab_map m = { .pool = pool, .bytes = bytes, .direction = dir };
	struct scatterlist *sg;
	size_t left = bytes;
	int i, err;

	if (!pci || pci->vendor != 0x1ae0 || pci->device != 0xabcd)
		return -ENODEV;
	if (!out || out->pages || out->buf || IS_ERR_OR_NULL(pool) || !bytes ||
	    bytes > SIZE_MAX - (PAGE_SIZE - 1) ||
	    (dir != DMA_TO_DEVICE && dir != DMA_FROM_DEVICE))
		return -EINVAL;
	m.dev = &pci->dev;
	m.buf = dma_buf_get(fd);
	if (IS_ERR(m.buf))
		return PTR_ERR(m.buf);
	err = -ERANGE;
	if (bytes > m.buf->size)
		goto fail;
	m.remote = gen_pool_alloc(pool, bytes);
	err = -ENOSPC;
	if (!m.remote)
		goto fail;
	m.attachment = dma_buf_attach(m.buf, &pci->dev);
	if (IS_ERR(m.attachment)) {
		err = PTR_ERR(m.attachment);
		m.attachment = NULL;
		goto fail;
	}
	m.sg = dma_buf_map_attachment_unlocked(m.attachment, dir);
	if (IS_ERR(m.sg)) {
		err = PTR_ERR(m.sg);
		m.sg = NULL;
		goto fail;
	}
	err = -ERANGE;
	for_each_sgtable_dma_sg(m.sg, sg, i) {
		size_t n = min_t(size_t, left, sg_dma_len(sg));

		if (!n || sg_dma_address(sg) > DMA_BIT_MASK(64) - (n - 1))
			goto fail;
		left -= n;
		if (!left)
			break;
	}
	if (left)
		goto fail;
	*out = m;
	return 0;
fail:
	flame_ab_unmap(&m);
	return err;
}

/* Process context, caller owns the mapping and serializes its lifetime. */
int flame_ab_pin(struct ab_map *out, struct gen_pool *pool, struct pci_dev *pci,
		 unsigned long addr, size_t bytes, enum dma_data_direction dir)
{
	struct ab_map m = { .pool = pool, .bytes = bytes, .direction = dir };
	unsigned int offset, flags = FOLL_LONGTERM;
	int pinned, err;

	if (!pci || pci->vendor != 0x1ae0 || pci->device != 0xabcd)
		return -ENODEV;
	if (!out || out->pages || out->buf || IS_ERR_OR_NULL(pool) ||
	    !current->mm || !bytes || bytes > INT_MAX ||
	    (dir != DMA_TO_DEVICE && dir != DMA_FROM_DEVICE))
		return -EINVAL;
	addr = untagged_addr(addr);
	if (!access_ok((void __user *)addr, bytes))
		return -EFAULT;
	if (dir == DMA_FROM_DEVICE)
		flags |= FOLL_WRITE;
	m.mm = current->mm;
	m.dev = &pci->dev;
	offset = offset_in_page(addr);
	m.nr = DIV_ROUND_UP(bytes + offset, PAGE_SIZE);
	err = account_locked_vm(m.mm, m.nr, true);
	if (err)
		return err;
	m.pages = kvmalloc_array(m.nr, sizeof(*m.pages), GFP_KERNEL);
	err = -ENOMEM;
	if (!m.pages)
		goto uncharge;
	pinned = pin_user_pages_fast(addr & PAGE_MASK, m.nr, flags, m.pages);
	if (pinned != (int)m.nr) {
		err = pinned < 0 ? pinned : -EFAULT;
		goto unpin;
	}
	err = sg_alloc_table_from_pages_segment(&m.user_sg, m.pages, m.nr,
			offset, bytes, dma_get_max_seg_size(m.dev), GFP_KERNEL);
	if (err)
		goto unpin;
	m.remote = gen_pool_alloc(pool, bytes);
	err = -ENOSPC;
	if (!m.remote)
		goto free_sg;
	err = dma_map_sgtable(m.dev, &m.user_sg, dir, 0);
	if (err) {
		gen_pool_free(pool, m.remote, bytes);
		goto free_sg;
	}
	mmgrab(m.mm);
	*out = m;
	out->sg = &out->user_sg;
	return 0;
free_sg:
	sg_free_table(&m.user_sg);
unpin:
	if (pinned > 0)
		unpin_user_pages(m.pages, pinned);
	kvfree(m.pages);
uncharge:
	account_locked_vm(m.mm, m.nr, false);
	return err;
}

/* Count is published only when every requested byte is covered. */
int flame_ab_plan(const struct ab_map *m, struct ab_chunk *chunks,
		  unsigned int capacity, unsigned int limit, unsigned int *count)
{
	struct ab_plan p = { .chunks = chunks, .capacity = capacity, .limit = limit };
	struct scatterlist *sg;
	int i, err;

	if (!count)
		return -EINVAL;
	*count = 0;
	if (!m || !m->sg || !m->bytes || !chunks || !m->dev || !m->dev->dma_mask)
		return -EINVAL;
	p.mask = *m->dev->dma_mask;
	p.left = m->bytes;
	p.remote = m->remote;
	for_each_sgtable_dma_sg(m->sg, sg, i) {
		err = ab_append(&p, sg_dma_address(sg), sg_dma_len(sg));
		if (err)
			return err;
		if (!p.left) {
			*count = p.count;
			return 0;
		}
	}
	return -ERANGE;
}

/* DBI window and silicon-specific override address supplied by board owner. */
static u32 ab_enter(struct ab_engine *e)
{
	u32 original = readl(e->override);
	if (original == ~0U)
		return original;

	writel(original | 7, e->override);
	readl(e->override);
	return original;
}

static void ab_leave(struct ab_engine *e, u32 original)
{
	if (original == ~0U)
		return;
	writel(original, e->override);
	readl(e->override);
}

static void ab_ring(struct ab_engine *e)
{
	bool read = e->map->direction == DMA_TO_DEVICE;
	void __iomem *r = e->regs;
	void __iomem *channel = r + (read ? 0x300 : 0x200);
	struct ab_chunk *c = e->chunks + e->progress.index;
	u64 src = read ? c->ap : c->remote;
	u64 dst = read ? c->remote : c->ap;

	writel(0x04000008, channel);
	writel(c->bytes, channel + 8);
	writel(lower_32_bits(src), channel + 12);
	writel(upper_32_bits(src), channel + 16);
	writel(lower_32_bits(dst), channel + 20);
	writel(upper_32_bits(dst), channel + 24);
	writel(0, r + (read ? 0x30 : 0x10));
	readl(r + (read ? 0xa0 : 0x4c));
}

/* Single process owner, init_completion before first use. */
int flame_ab_begin(struct ab_engine *e, struct ab_map *m, struct ab_chunk *chunks,
		   unsigned int capacity, unsigned int limit)
{
	unsigned long flags;
	unsigned int count;
	u32 old, mask;
	bool read;
	int err;

	if (!e || !e->regs || !e->override || !e->dbi_lock || !m)
		return -EINVAL;
	if (m->busy || e->map)
		return -EBUSY;
	err = flame_ab_plan(m, chunks, capacity, limit, &count);
	if (err)
		return err;
	read = m->direction == DMA_TO_DEVICE;
	spin_lock_irqsave(e->dbi_lock, flags);
	old = ab_enter(e);
	if (old == ~0U) {
		err = -ENOLINK;
		goto leave;
	}
	writel(1, e->regs + (read ? 0x2c : 0xc));
	writel(0x10001, e->regs + (read ? 0xac : 0x58));
	if (readl(e->regs + (read ? 0xa0 : 0x4c)) & 0x10001) {
		err = -EIO;
		goto leave;
	}
	mask = readl(e->regs + (read ? 0xa8 : 0x54));
	writel(mask & ~0x10001, e->regs + (read ? 0xa8 : 0x54));
	reinit_completion(&e->completion);
	m->busy = true;
	e->map = m;
	e->chunks = chunks;
	e->progress = (struct ab_progress){ AB_ACTIVE, 0, count, 0 };
	ab_ring(e);
leave:
	ab_leave(e, old);
	spin_unlock_irqrestore(e->dbi_lock, flags);
	return err;
}

irqreturn_t flame_ab_irq(int irq, void *data)
{
	struct ab_engine *e = data;
	irqreturn_t result = IRQ_NONE;
	unsigned long flags;
	u32 old, status;
	bool read;

	spin_lock_irqsave(e->dbi_lock, flags);
	if (e->progress.phase != AB_ACTIVE)
		goto out;
	read = e->map->direction == DMA_TO_DEVICE;
	old = ab_enter(e);
	status = readl(e->regs + (read ? 0xa0 : 0x4c));
	if (old == ~0U || status == ~0U) {
		e->progress.phase = AB_FAULT;
		e->progress.error = -ENOLINK;
	} else if (ab_event(&e->progress, status)) {
		writel(status & 0x10001, e->regs + (read ? 0xac : 0x58));
		readl(e->regs + (read ? 0xa0 : 0x4c));
		if (e->progress.phase == AB_ACTIVE)
			ab_ring(e);
		result = IRQ_HANDLED;
	}
	ab_leave(e, old);
	if (e->progress.phase != AB_ACTIVE)
		complete(&e->completion);
out:
	spin_unlock_irqrestore(e->dbi_lock, flags);
	return result;
}

static void ab_release_map(struct ab_engine *e)
{
	e->map->busy = false;
	e->map = NULL;
	e->chunks = NULL;
	e->progress.phase = AB_IDLE;
}

int flame_ab_wait(struct ab_engine *e, unsigned long timeout_jiffies)
{
	unsigned long flags;
	int ret;

	if (!e->map)
		return -EINVAL;
	wait_for_completion_timeout(&e->completion, timeout_jiffies);
	spin_lock_irqsave(e->dbi_lock, flags);
	ab_expire(&e->progress);
	ret = e->progress.error;
	if (e->progress.phase == AB_DONE)
		ab_release_map(e);
	spin_unlock_irqrestore(e->dbi_lock, flags);
	return ret;
}

/* Owner must stop/reset hardware and synchronize IRQs before release. */
int flame_ab_recover(struct ab_engine *e, bool drained)
{
	unsigned long flags;
	int ret = -EBUSY;

	spin_lock_irqsave(e->dbi_lock, flags);
	if (drained && e->progress.phase == AB_FAULT) {
		ab_release_map(e);
		ret = 0;
	}
	spin_unlock_irqrestore(e->dbi_lock, flags);
	return ret;
}
