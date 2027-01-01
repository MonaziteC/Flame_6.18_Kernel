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
	bool busy;
	struct page **pages;
	struct mm_struct *mm;
	unsigned int nr;
	struct device *dev;
	struct sg_table user_sg;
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

#include "span.h"
int flame_ab_pin(struct ab_map *, struct gen_pool *, struct pci_dev *,
		 unsigned long, size_t, enum dma_data_direction);
int flame_ab_plan(const struct ab_map *, struct ab_chunk *, unsigned int,
		  unsigned int, unsigned int *);

#include <linux/interrupt.h>
#include <linux/completion.h>
#include "irq.h"

/* Owner holds power, exclusive channel 0, both IRQ routes and DBI windows. */
struct ab_engine {
	spinlock_t *dbi_lock;
	void __iomem *override, *regs;
	struct ab_progress progress;
	struct completion completion;
	struct ab_map *map;
	struct ab_chunk *chunks;
};
int flame_ab_begin(struct ab_engine *, struct ab_map *, struct ab_chunk *,
		   unsigned int, unsigned int);
irqreturn_t flame_ab_irq(int, void *);
int flame_ab_wait(struct ab_engine *, unsigned long);
int flame_ab_recover(struct ab_engine *, bool);
