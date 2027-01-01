// SPDX-License-Identifier: GPL-2.0-only
/* DBI window and silicon-specific override address supplied by board owner. */
static u32 ab_enter(struct ab_engine *e)
{
	u32 original = readl(e->override);
	if (original == ~0U)
		return original;

	writel(original | 7, e->override);
	if (readl(e->override) != (original | 7)) {
		writel(original, e->override);
		readl(e->override);
		return ~0U;
	}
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
	u32 old = ~0U, mask;
	bool read;
	int err;

	if (!e || !e->regs || !e->override || !e->dbi_lock || !m)
		return -EINVAL;
	if (!e->owner_dev || e->owner_dev != m->dev)
		return -EXDEV;
	if (!e->check_lease)
		return -EOPNOTSUPP;
	if (e->rd_irq <= 0 || e->wr_irq <= 0 || e->rd_irq == e->wr_irq)
		return -ENXIO;
	spin_lock_irqsave(e->dbi_lock, flags);
	if (m->busy || e->map || e->progress.phase != AB_IDLE) {
		spin_unlock_irqrestore(e->dbi_lock, flags);
		return -EBUSY;
	}
	/* Reserve channel before planning: a rejected second submit must not
	 * modify the descriptor storage still owned by the first transfer. */
	m->busy = true;
	e->map = m;
	spin_unlock_irqrestore(e->dbi_lock, flags);
	err = flame_ab_plan(m, chunks, capacity, limit, &count);
	read = m->direction == DMA_TO_DEVICE;
	spin_lock_irqsave(e->dbi_lock, flags);
	if (err)
		goto leave;
	err = e->check_lease(e);
	if (err)
		goto leave;
	old = ab_enter(e);
	if (old == ~0U) {
		err = -ENOLINK;
		goto leave;
	}
	writel(1, e->regs + (read ? 0x2c : 0xc));
	if (readl(e->regs + (read ? 0x2c : 0xc)) != 1) {
		err = -EIO;
		goto leave;
	}
	writel(0x10001, e->regs + (read ? 0xac : 0x58));
	if (readl(e->regs + (read ? 0xa0 : 0x4c)) & 0x10001) {
		err = -EIO;
		goto leave;
	}
	mask = readl(e->regs + (read ? 0xa8 : 0x54));
	if (mask == ~0U) {
		err = -ENOLINK;
		goto leave;
	}
	writel(mask & ~0x10001, e->regs + (read ? 0xa8 : 0x54));
	if (readl(e->regs + (read ? 0xa8 : 0x54)) & 0x10001) {
		err = -EIO;
		goto leave;
	}
	reinit_completion(&e->completion);
	e->chunks = chunks;
	e->progress = (struct ab_progress){ AB_ACTIVE, 0, count, 0 };
	ab_ring(e);
leave:
	if (err) {
		m->busy = false;
		e->map = NULL;
	}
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
	if (irq != (read ? e->rd_irq : e->wr_irq))
		goto out;
	old = ab_enter(e);
	status = old == ~0U ? ~0U : readl(e->regs + (read ? 0xa0 : 0x4c));
	if (old == ~0U || status == ~0U) {
		e->progress.phase = AB_FAULT;
		e->progress.error = -ENOLINK;
		result = IRQ_HANDLED;
	} else if (ab_event(&e->progress, status)) {
		writel(status & 0x10001, e->regs + (read ? 0xac : 0x58));
		status = readl(e->regs + (read ? 0xa0 : 0x4c));
		if (status & 0x10001) {
			e->progress.phase = AB_FAULT;
			e->progress.error = status == ~0U ? -ENOLINK : -EIO;
		} else if (e->progress.phase == AB_ACTIVE)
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

/* No fault-release helper: a caller-supplied boolean is not evidence that
 * the link, both IRQ routes and the engine are drained. Fail closed. */
