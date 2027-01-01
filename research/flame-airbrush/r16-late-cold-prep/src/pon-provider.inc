/* Exact TLMM GPIO29 native-provider operations.  No arbitrary register API.
 * Callers hold the original cold lifecycle lease and provider device lock;
 * prepare and restore are only reachable with the claimed exact descriptor. */
#ifdef CONFIG_FLAME_ABC_COLD_ID
static struct msm_pinctrl *abc_tlmm_provider(struct device *provider,unsigned pin)
{
	struct msm_pinctrl *pctrl;
	const struct msm_pingroup *g;
	struct device_node *np;
	bool exact;

	np=of_find_node_by_path("/soc@0/pinctrl@3100000");
	exact=np && provider && provider->of_node==np;
	of_node_put(np);
	if (!exact || (pin!=29 && pin!=41) || !provider->driver ||
	    !of_device_is_compatible(provider->of_node,"qcom,sm8150-pinctrl"))
		return NULL;
	pctrl=dev_get_drvdata(provider);
	if (!pctrl || pctrl->dev!=provider || pctrl->soc->ngroups<=pin ||
	    !gpiochip_line_is_valid(&pctrl->chip,pin) || pctrl->soc->gpio_func)
		return NULL;
	g=&pctrl->soc->groups[pin];
	if (!g->nfuncs || !g->grp.name || strcmp(g->grp.name,pin==29?"gpio29":"gpio41") ||
	    g->mux_bit != 2 || g->oe_bit != 9 || g->pull_bit != 0 ||
	    g->drv_bit != 6 || g->in_bit != 0 || g->out_bit != 1)
		return NULL;
	return pctrl;
}
static struct flame_abc_pon_state abc_tlmm_sample(struct msm_pinctrl *pctrl,unsigned pin)
{
	const struct msm_pingroup *g=&pctrl->soc->groups[pin];
	u32 ctl=msm_readl_ctl(pctrl,g),io=msm_readl_io(pctrl,g);
	return (struct flame_abc_pon_state) {
		.mux=(ctl>>g->mux_bit)&(BIT(order_base_2(g->nfuncs))-1),
		.oe=!!(ctl&BIT(g->oe_bit)),.pull=(ctl>>g->pull_bit)&3,
		.drive=(ctl>>g->drv_bit)&7,.latch=!!(io&BIT(g->out_bit)),
		.sample=!!(io&BIT(g->in_bit)),
	};
}
int flame_abc_pon_snapshot(struct device *provider,struct flame_abc_pon_state *s)
{
	struct msm_pinctrl *p=abc_tlmm_provider(provider,29);
	unsigned long flags;
	if (!p) return -ENODEV;
	raw_spin_lock_irqsave(&p->lock,flags);
	*s=abc_tlmm_sample(p,29);
	raw_spin_unlock_irqrestore(&p->lock,flags);
	return 0;
}
int flame_abc_pon_is(struct device *provider,unsigned int active)
{
	struct flame_abc_pon_state s;
	int ret=flame_abc_pon_snapshot(provider,&s);
	if (ret) return ret;
	return active>1 || s.mux || !s.oe || s.pull || s.drive ||
		s.latch!=active || s.sample!=active ? -EPROTO : 0;
}
static bool abc_tlmm_claimed(struct msm_pinctrl *p,struct gpio_desc *d,unsigned pin)
{
	struct gpio_device *gd;
	if (IS_ERR_OR_NULL(d) || gpiod_is_active_low(d))
		return false;
	gd=gpiod_to_gpio_device(d);
	return !IS_ERR_OR_NULL(gd) && gd==p->chip.gpiodev &&
	       gpio_device_get_desc(gd,pin)==d;
}
/* Set only stock pull/drive fields while low output is already verified.
 * Uses native TLMM provider lock, not userspace MMIO or an open setter. */
static int abc_pon_pull_drive_low(struct msm_pinctrl *p,u8 pull,u8 drive)
{
	const struct msm_pingroup *g=&p->soc->groups[29];
	struct flame_abc_pon_state s;
	unsigned long flags;
	u32 ctl;
	int ret=-EPROTO;
	if (pull>1 || drive>7) return ret;
	raw_spin_lock_irqsave(&p->lock,flags);
	s=abc_tlmm_sample(p,29);
	if (!abc_pon_admissible(&s) && s.oe) {
		ctl=msm_readl_ctl(p,g);
		ctl &= ~((3U<<g->pull_bit)|(7U<<g->drv_bit));
		ctl |= (u32)pull<<g->pull_bit | (u32)drive<<g->drv_bit;
		/* Skip unchanged write. Latch and OE are not modified here. */
		if (s.pull!=pull || s.drive!=drive)
			msm_writel_ctl(ctl,p,g);
		s=abc_tlmm_sample(p,29);
		if (!abc_pon_admissible(&s) && s.oe &&
		    s.pull==pull && s.drive==drive)
			ret=0;
	}
	raw_spin_unlock_irqrestore(&p->lock,flags);
	return ret;
}
int flame_abc_pon_prepare(struct device *provider,struct gpio_desc *desc,
			  const struct flame_abc_pon_state *old)
{
	struct msm_pinctrl *p=abc_tlmm_provider(provider,29);
	struct flame_abc_pon_state s;
	int ret;
	if (!p || !abc_tlmm_claimed(p,desc,29) || abc_pon_admissible(old))
		return -ENODEV;
	ret=flame_abc_pon_snapshot(provider,&s);
	if (ret || memcmp(&s,old,sizeof(s))) return ret?ret:-EPROTO;
	/* Native GPIO direction_output sets latch first, then enables output.
	 * If already output-low, no direction transition required. */
	if (!s.oe) {
		ret=gpiod_direction_output_raw(desc,0);
		if (ret) return ret;
	}
	ret=abc_pon_pull_drive_low(p,0,0);
	return ret?ret:flame_abc_pon_is(provider,0);
}
/* If restoring an original GPIO input exposes a high/floating PON,
 * reassert *owned exact* low and hold it. This is containment, never
 * successful restoration. A changed/unknown alternate function or
 * latch is not driven; caller quarantines regardless. */
static void abc_pon_contain(struct device *provider,struct gpio_desc *desc,
			    struct msm_pinctrl *p,
			    const struct flame_abc_pon_state *old)
{
	struct flame_abc_pon_state now;
	if (flame_abc_pon_snapshot(provider,&now) || now.mux || now.latch ||
	    (now.pull!=old->pull && now.pull) ||
	    (now.drive!=old->drive && now.drive))
		return;
	if (gpiod_direction_output_raw(desc,0))
		return;
	/* Even failed config readback leaves the native low-output request;
	 * the caller keeps ownership/quarantine and never calls it success. */
	(void)abc_pon_pull_drive_low(p,0,0);
}
int flame_abc_pon_restore(struct device *provider,struct gpio_desc *desc,
			  const struct flame_abc_pon_state *old)
{
	struct msm_pinctrl *p=abc_tlmm_provider(provider,29);
	struct flame_abc_pon_state s;
	int ret;
	if (!p || !abc_tlmm_claimed(p,desc,29) || abc_pon_admissible(old))
		return -ENODEV;
	ret=flame_abc_pon_snapshot(provider,&s);
	if (ret) return ret;
	if (!memcmp(&s,old,sizeof(s))) return 0;
	if (abc_pon_admissible(&s) || !s.oe ||
	    (s.pull!=old->pull && s.pull) ||
	    (s.drive!=old->drive && s.drive))
		return -EPROTO;
	ret=abc_pon_pull_drive_low(p,old->pull,old->drive);
	if (ret) return ret;
	if (!old->oe) {
		ret=gpiod_direction_input(desc);
		if (ret) goto failed_release;
	}
	ret=flame_abc_pon_snapshot(provider,&s);
	if (ret || memcmp(&s,old,sizeof(s))) {
		if (!ret) ret=-EPROTO;
		goto failed_release;
	}
	return 0;
failed_release:
	abc_pon_contain(provider,desc,p,old);
	return ret;
}
/* Stock S2MPG01 INTB is GPIO41 input, 2mA pull-up. No IRQ handler or
 * bus access is needed for the polling ID. Never drive it. Preserve
 * original input configuration including latch; input sample is observed
 * but not assumed high while the PMIC is off. */
int flame_abc_intb_snapshot(struct device *provider,struct flame_abc_pon_state *s)
{
	struct msm_pinctrl *p=abc_tlmm_provider(provider,41);
	unsigned long flags;
	if (!p) return -ENODEV;
	raw_spin_lock_irqsave(&p->lock,flags);
	*s=abc_tlmm_sample(p,41);
	raw_spin_unlock_irqrestore(&p->lock,flags);
	return 0;
}
static int abc_intb_change(struct device *provider,struct gpio_desc *desc,
			    const struct flame_abc_pon_state *old,bool restore)
{
	struct msm_pinctrl *p=abc_tlmm_provider(provider,41);
	const struct msm_pingroup *g;
	struct flame_abc_pon_state now;
	u8 pull=restore?old->pull:3,drive=restore?old->drive:0;
	unsigned long flags;
	u32 ctl;
	int ret=-EPROTO;
	if (!p || !abc_tlmm_claimed(p,desc,41) || abc_intb_admissible(old))
		return -ENODEV;
	g=&p->soc->groups[41];
	raw_spin_lock_irqsave(&p->lock,flags);
	now=abc_tlmm_sample(p,41);
	if (abc_intb_admissible(&now) || now.latch!=old->latch ||
	    (!restore && !abc_intb_equal(&now,old)) ||
	    (restore && ((now.pull!=old->pull && now.pull!=3) ||
			 (now.drive!=old->drive && now.drive!=0))))
		goto out;
	ctl=msm_readl_ctl(p,g);
	ctl &= ~((3U<<g->pull_bit)|(7U<<g->drv_bit));
	ctl |= (u32)pull<<g->pull_bit | (u32)drive<<g->drv_bit;
	if (now.pull!=pull || now.drive!=drive)
		msm_writel_ctl(ctl,p,g);
	now=abc_tlmm_sample(p,41);
	if (!abc_intb_admissible(&now) && now.latch==old->latch &&
	    now.pull==pull && now.drive==drive)
		ret=0;
out:
	raw_spin_unlock_irqrestore(&p->lock,flags);
	return ret;
}
int flame_abc_intb_prepare(struct device *provider,struct gpio_desc *desc,
			    const struct flame_abc_pon_state *old)
{
	return abc_intb_change(provider,desc,old,false);
}
int flame_abc_intb_restore(struct device *provider,struct gpio_desc *desc,
			    const struct flame_abc_pon_state *old)
{
	return abc_intb_change(provider,desc,old,true);
}
#endif
