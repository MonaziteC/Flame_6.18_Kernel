// SPDX-License-Identifier: GPL-2.0-only
#ifndef FLAME_ABC_COLD_PREP_H
#define FLAME_ABC_COLD_PREP_H
/* Pure, conservative planners usable with kernel and host fixtures. No IO.
 * The raw field encodings are from pinctrl-sm8150.c and pinctrl-spmi-gpio.c.
 * PON guard intentionally does not normalize active alternate functions,
 * a high latch, high sampled pad, pull-up/keeper or an unknown field. */
static inline int abc_pon_admissible(const struct flame_abc_pon_state *s)
{
	return s->mux == 0 && s->oe <= 1 && s->pull <= 1 &&
		s->drive <= 7 && !s->latch && !s->sample ? 0 : -EPROTO;
}
static inline int abc_intb_admissible(const struct flame_abc_pon_state *s)
{
	return !s->mux && !s->oe && s->pull<=3 && s->drive<=7 &&
	       s->latch<=1 && s->sample<=1 ? 0 : -EPROTO;
}
static inline bool abc_intb_equal(const struct flame_abc_pon_state *a,
				   const struct flame_abc_pon_state *b)
{
	return a->mux==b->mux && a->oe==b->oe && a->pull==b->pull &&
	       a->drive==b->drive && a->latch==b->latch;
}
static inline int abc_pmic_admissible(const struct flame_abc_pmic_state *s,
				      bool perst)
{
	unsigned int sources;

	if (s->type != 0x10 || s->kind < 0x10 || s->kind > 0x13)
		return -EOPNOTSUPP;
	sources = s->kind == 0x10 ? 1 : s->kind == 0x13 ? 3 : 2;
	if (s->vin >= sources || s->pull > 5 || s->mode > 1 ||
	    s->dtest || s->src || s->enabled > 1 || s->status > 1 ||
	    (s->enabled && s->status))
		return -EPROTO;
	if (!perst)
		return s->mode == 0 && sources > 1 ? 0 : -EOPNOTSUPP;
	/* OEM does not prescribe PERST VIN or strength. Retain observed
	 * supported VIN and actual CMOS nonzero-strength output driver.
	 * No transformation from unknown buffer, alternate function, active
	 * high/reset or analog state. */
	return !(s->drive & 0x30) && (s->drive & 3) ? 0 : -EPROTO;
}
static inline struct flame_abc_pmic_state
abc_pmic_target(struct flame_abc_pmic_state s, bool perst)
{
	s.mode = perst ? 1 : 0;
	s.pull = perst ? 4 : 5;
	if (!perst)
		s.vin = 1;
	s.enabled = 1;
	s.status = 0;
	return s;
}
static inline bool abc_pmic_equal(const struct flame_abc_pmic_state *a,
				  const struct flame_abc_pmic_state *b)
{
	return a->type == b->type && a->kind == b->kind &&
	       a->mode == b->mode && a->vin == b->vin &&
	       a->pull == b->pull && a->dtest == b->dtest &&
	       a->src == b->src && a->drive == b->drive &&
	       a->enabled == b->enabled &&
	       (!a->enabled || a->status == b->status);
}
/* Failed writes may still have changed a field. Rollback can recover a
 * known intermediate; no source/buffer/subtype/alternate mode drift.
 * When enabled, low status is mandatory; disabled status isn't proof. */
static inline bool abc_pmic_intermediate(
	const struct flame_abc_pmic_state *orig,
	const struct flame_abc_pmic_state *now, bool perst)
{
	struct flame_abc_pmic_state t = abc_pmic_target(*orig, perst);
	if (abc_pmic_admissible(now, perst))
		return false;
	return now->type == orig->type && now->kind == orig->kind &&
	       now->dtest == orig->dtest && now->src == orig->src &&
	       now->drive == orig->drive &&
	       (now->mode == orig->mode || now->mode == t.mode) &&
	       (now->vin == orig->vin || now->vin == t.vin) &&
	       (now->pull == orig->pull || now->pull == t.pull) &&
	       (now->enabled == orig->enabled || now->enabled == t.enabled);
}
#endif
