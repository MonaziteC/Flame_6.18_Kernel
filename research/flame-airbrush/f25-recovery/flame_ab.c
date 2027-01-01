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
	if (i == SMPS2 && b->s60_us)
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
	if (b->ldo4_us != 8000 || b->ldo5_us || b->s60_us || b->smps2_us)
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

#include "engine.inc"
#include "endpoint.inc"
