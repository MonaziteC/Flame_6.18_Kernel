// SPDX-License-Identifier: GPL-2.0-only
/* Only channel zero is owned. Abort takes precedence over completion. */
enum ab_phase { AB_IDLE, AB_ACTIVE, AB_DONE, AB_FAULT };
struct ab_progress {
	enum ab_phase phase;
	unsigned int index, count;
	int error;
};

static inline int ab_event(struct ab_progress *p, unsigned int status)
{
	if (p->phase != AB_ACTIVE || !(status & 0x10001))
		return 0;
	if (status & 0x10000) {
		p->phase = AB_FAULT;
		p->error = -EIO;
	} else if (++p->index == p->count) {
		p->phase = AB_DONE;
	}
	return 1;
}

static inline void ab_expire(struct ab_progress *p)
{
	if (p->phase == AB_ACTIVE) {
		p->phase = AB_FAULT;
		p->error = -ETIMEDOUT;
	}
}
