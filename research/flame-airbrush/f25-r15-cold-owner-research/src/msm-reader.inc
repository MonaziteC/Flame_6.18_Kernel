/* Exact stock GPIO29 state, native provider register and lock access only.
 * Caller holds provider's device lock and validated manual lifetime lease. */
#ifdef CONFIG_FLAME_ABC_COLD_ID
int flame_abc_pon_is(struct device *provider, unsigned int active)
{
	struct msm_pinctrl *pctrl;
	const struct msm_pingroup *g;
	unsigned long irqflags;
	u32 ctl, io, mux;
	if (!provider || !provider->driver || active>1 ||
	    !of_device_is_compatible(provider->of_node,"qcom,sm8150-pinctrl"))
		return -ENODEV;
	pctrl=dev_get_drvdata(provider);
	if (!pctrl || pctrl->dev!=provider || pctrl->soc->ngroups<=29 ||
	    !gpiochip_line_is_valid(&pctrl->chip,29)) return -ENODEV;
	g=&pctrl->soc->groups[29];
	if (!g->nfuncs || !g->grp.name || strcmp(g->grp.name,"gpio29")) return -ENODEV;
	raw_spin_lock_irqsave(&pctrl->lock,irqflags);
	ctl=msm_readl_ctl(pctrl,g);
	io=msm_readl_io(pctrl,g);
	raw_spin_unlock_irqrestore(&pctrl->lock,irqflags);
	mux=(ctl>>g->mux_bit)&(BIT(order_base_2(g->nfuncs))-1);
	if (mux!=pctrl->soc->gpio_func ||
	    !(ctl&BIT(g->oe_bit)) || ((ctl>>g->pull_bit)&3)!=MSM_NO_PULL ||
	    ((ctl>>g->drv_bit)&7)!=0 ||
	    !!(io&BIT(g->out_bit))!=active || !!(io&BIT(g->in_bit))!=active)
		return -EPROTO;
	return 0;
}
#endif
