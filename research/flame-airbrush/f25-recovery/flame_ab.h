/* SPDX-License-Identifier: GPL-2.0-only */
#include <linux/regulator/consumer.h>
#include <linux/i2c.h>
#include <linux/spi/spi.h>
#include "sequence.h"

struct ab_board {
	struct ab_sequence seq;
	bool online;
	struct regulator *rail[AB_COUNT];
	unsigned int ldo5_us, ldo4_us, smps2_us, s60_us;
};
int flame_ab_on(struct ab_board *, struct i2c_client *, u8);
int flame_ab_off(struct ab_board *);
int flame_ab_read(struct ab_board *, struct spi_device *, u32, u32 *);

#include <linux/dma-buf.h>
#include <linux/genalloc.h>
#include <linux/pci.h>

struct ab_map {
	struct dma_buf *buf;
	struct dma_buf_attachment *attachment;
	struct sg_table *sg;
	struct gen_pool *pool;
	unsigned long remote;
	size_t bytes;
	enum dma_data_direction direction;
};
struct gen_pool *flame_ab_pool(unsigned long, size_t);
int flame_ab_map(struct ab_map *, struct gen_pool *, struct pci_dev *,
		 int, size_t, enum dma_data_direction);
void flame_ab_unmap(struct ab_map *);
