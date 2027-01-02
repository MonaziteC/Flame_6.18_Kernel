/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef FLAME_OBSERVED_COLD_H
#define FLAME_OBSERVED_COLD_H
/* An attempted operation can fail independently of its off transition.
 * Keep both errors even if GPIO restoration or client teardown later fails.
 * Access serialized by result_lock. Never store or report an unverified ID. */
struct cold_trace {
 const char *first, *release;
 int error, release_error;
 unsigned int reads;
 bool started, restored;
};
static inline int observed_once(const struct cold_ops *o, void *ctx, bool *owned,
                                u8 *out, struct cold_trace *t)
{
 int a=-1,b,rc,down;
 const char *where="cold-before-pon";
 *t=(struct cold_trace){.first="none",.release="none"};
 *owned=false;
 rc=o->pre(ctx);
 if (rc) goto fail_cold;
 /* A second sample after settling must agree before asserting PON. */
 o->delay(ctx);
 where="cold-settle";
 rc=o->pre(ctx);
 if (rc) goto fail_cold;
 t->started=true;
 *owned=true;
 where="pon-high";
 rc=o->pon(ctx,true);
 if (rc) goto off;
 where="ready-rise";
 rc=o->ready(ctx,true);
 if (rc) goto off;
 where="id-first";
 a=o->id(ctx);
 if (a<0 || a>255) {rc=a<0?a:-EIO;goto off;}
 t->reads=1;
 o->delay(ctx);
 where="ready-between";
 rc=o->ready(ctx,true);
 if (rc) goto off;
 where="id-second";
 b=o->id(ctx);
 if (b<0 || b>255) {rc=b<0?b:-EIO;goto off;}
 t->reads=2;
 where="id-mismatch";
 if (b!=a) {rc=-EIO;goto off;}
 where="ready-after";
 rc=o->ready(ctx,true);
off:
 if (rc) {t->first=where;t->error=rc;}
 t->release="pon-low";
 down=o->pon(ctx,false);
 if (!down) {t->release="ready-fall";down=o->ready(ctx,false);}
 if (!down) {
  /* Catch a rebound before restoring the original pin owners. */
  o->delay(ctx);
  t->release="cold-recheck";
  down=o->pre(ctx);
 }
 if (down) {t->release_error=down;return down;}
 t->release="none";
 t->restored=true;
 *owned=false;
 if (!rc) *out=(u8)a;
 return rc;
fail_cold:
 t->first=where;t->error=rc;
 return rc;
}
#endif
