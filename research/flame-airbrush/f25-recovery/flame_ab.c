// SPDX-License-Identifier: GPL-2.0-only
#include <linux/delay.h>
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
	if (m->sg)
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
	if (!out || out->buf || IS_ERR_OR_NULL(pool) || !bytes ||
	    bytes > SIZE_MAX - (PAGE_SIZE - 1) ||
	    (dir != DMA_TO_DEVICE && dir != DMA_FROM_DEVICE))
		return -EINVAL;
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
