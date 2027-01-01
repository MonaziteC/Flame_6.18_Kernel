/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef FLAME_ABC_COLD_SEQ_H
#define FLAME_ABC_COLD_SEQ_H
struct cold_ops {
	int (*pre)(void *ctx);     /* electrical state unchanged, cold */
	int (*pon)(void *ctx, bool on); /* one reviewed GPIO line */
	int (*ready)(void *ctx, bool on); /* wait exact phase (bounded) */
	int (*id)(void *ctx);      /* byte, or errno */
	void (*delay)(void *ctx);
};
/* Owned is set before first changing op, also on ambiguous/errored output.
 * Failed/unknown rollback keeps the PON/READY and provider protections.
 * Never publish a byte unless release was proved, even when reads agree. */
static inline int cold_once(const struct cold_ops *o, void *ctx, bool *owned, u8 *out)
{
	int ret, a=-1, b, down;
	*owned=false;
	ret=o->pre(ctx); if (ret) return ret;
	*owned=true;
	ret=o->pon(ctx,true); if (ret) goto off;
	ret=o->ready(ctx,true); if (ret) goto off;
	a=o->id(ctx);
	if (a<0 || a>255) {ret=a<0?a:-EIO; goto off;}
	o->delay(ctx);
	ret=o->ready(ctx,true); if (ret) goto off;
	b=o->id(ctx);
	if (b<0 || b!=a) { ret=b<0?b:-EIO; goto off; }
	ret=o->ready(ctx,true);
off:
	down=o->pon(ctx,false);
	if (!down) down=o->ready(ctx,false);
	if (down) return down;
	*owned=false;
	if (!ret) *out=a;
	return ret;
}
#endif
