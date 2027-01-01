/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef FLAME_OBS_SEQ_H
#define FLAME_OBS_SEQ_H
struct flame_seq_ops {
	int (*powered_ready)(void *);
	int (*spend_once)(void *);
	int (*chipid_read)(void *);
	void (*gap)(void *);
};
static inline int flame_obs_seq(const struct flame_seq_ops *op, void *ctx, u8 *out)
{
	int ret, first, second;
	ret=op->powered_ready(ctx);
	if (ret) return ret;
	ret=op->spend_once(ctx);
	if (ret) return ret;
	first=op->chipid_read(ctx);
	if (first<0 || first>255) return first<0?first:-EIO;
	op->gap(ctx);
	ret=op->powered_ready(ctx);
	if (ret) return ret;
	second=op->chipid_read(ctx);
	if (second<0) return second;
	if (second!=first) return -EIO;
	ret=op->powered_ready(ctx);
	if (ret) return ret;
	*out=first;
	return 0;
}
#endif
