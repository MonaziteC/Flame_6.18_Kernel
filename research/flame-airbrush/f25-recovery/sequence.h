// SPDX-License-Identifier: GPL-2.0-only
/* Serialized by the board owner. A failed release keeps its dependencies. */
enum ab_rail { SMPS2, LDO1, SMPS3, LDO4, LDO5, SMPS1, LDO3, LDO2, AB_COUNT };
struct ab_sequence {
	unsigned int held;
	int rollback;
	int (*set)(void *, unsigned int, int);
	void *context;
};

static inline int ab_stop(struct ab_sequence *s)
{
	while (s->held) {
		int err = s->set(s->context, s->held - 1, 0);

		if (err)
			return err;
		s->held--;
	}
	return 0;
}

static inline int ab_start(struct ab_sequence *s)
{
	if (s->held)
		return -EBUSY;
	s->rollback = 0;
	while (s->held < AB_COUNT) {
		int err = s->set(s->context, s->held, 1);

		if (err) {
			s->rollback = ab_stop(s);
			return err;
		}
		s->held++;
	}
	return 0;
}
