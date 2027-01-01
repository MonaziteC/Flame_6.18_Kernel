/* Exact PM8150L GPIO11 READY and GPIO2 PERST, already explicitly owned.
 * No generic userspace register API. A supported native LV/MV normal
 * digital pad is mandatory. Only mode/VIN/pull/master-enable may change;
 * never modify source/latch, output buffer/strength, DTEST or GPIO1. */
#ifdef CONFIG_FLAME_ABC_COLD_ID
static struct pmic_gpio_state *abc_pmic_provider(struct device *provider)
{
	struct device_node *np;
	struct pmic_gpio_state *state;
	bool exact;

	np=of_find_node_by_path("/soc@0/spmi@c440000/pmic@4/gpio@c000");
	exact=np && provider && provider->of_node==np;
	of_node_put(np);
	if (!exact || !provider->driver ||
	    !of_device_is_compatible(provider->of_node,"qcom,pm8150l-gpio"))
		return NULL;
	state=dev_get_drvdata(provider);
	if (!state || state->dev!=provider || state->usid!=4 ||
	    state->pid_base!=0xc0 || !state->ctrl || !state->map ||
	    state->chip.ngpio<11 || regmap_get_device(state->map)!=provider->parent)
		return NULL;
	return state;
}
static int abc_pmic_read_fields(struct pmic_gpio_state *state,unsigned int pin,
			        struct flame_abc_pmic_state *r)
{
	struct pmic_gpio_pad *pad;
	static const u8 offsets[]={4,5,0x40,0x41,0x42,0x43,0x44,0x45,0x46,0x10};
	static const u8 masks[]={0xff,0xff,3,7,7,0x87,0x8f,0x33,0x80,1};
	u8 v[ARRAY_SIZE(offsets)];
	unsigned int raw,i;
	int ret;

	if (pin!=1 && pin!=10 && pin!=0) return -EINVAL;
	pad=state->ctrl->desc->pins[pin].drv_data;
	if (!pad || pad->base!=0xc000+pin*0x100) return -ENODEV;
	for (i=0;i<ARRAY_SIZE(offsets);i++) {
		ret=regmap_read_bypassed(state->map,pad->base+offsets[i],&raw);
		if (ret) return ret;
		v[i]=raw&masks[i];
	}
	*r=(struct flame_abc_pmic_state){
		.type=v[0],.kind=v[1],.mode=v[2],.vin=v[3],.pull=v[4],
		.dtest=v[5],.src=v[6],.drive=v[7],.enabled=!!v[8],.status=v[9],
	};
	return 0;
}
int flame_abc_pmic_snapshot(struct device *provider,unsigned int pin,
			    struct flame_abc_pmic_state *r)
{
	struct pmic_gpio_state *state=abc_pmic_provider(provider);
	int ret;
	if (!state) return -ENODEV;
	if (!mutex_trylock(&state->ctrl->mutex)) return -EBUSY;
	ret=abc_pmic_read_fields(state,pin,r);
	mutex_unlock(&state->ctrl->mutex);
	return ret;
}
/* Preserve every unmodified/reserved bit. All writes target the proved
 * dedicated pads and fixed documented fields. Re-read actual success;
 * a failing SPMI transaction may nevertheless have made a write. */
static int abc_pmic_write_field(struct pmic_gpio_state *state,unsigned int pin,
				u8 off,u8 mask,u8 value)
{
	unsigned int addr=0xc000+pin*0x100+off,raw;
	int ret=regmap_update_bits(state->map,addr,mask,value);
	if (ret) return ret;
	ret=regmap_read_bypassed(state->map,addr,&raw);
	return ret?ret:(raw&mask)==value?0:-EIO;
}
static bool abc_pmic_claimed(struct pmic_gpio_state *state,struct gpio_desc *desc,
			     unsigned int pin)
{
	struct gpio_device *gd;
	struct pin_desc *pd;
	if (IS_ERR_OR_NULL(desc) || (pin!=1 && pin!=10) ||
	    gpiod_is_active_low(desc)!=(pin==1)) return false;
	gd=gpiod_to_gpio_device(desc);
	pd=pin_desc_get(state->ctrl,pin);
	return !IS_ERR_OR_NULL(gd) && gd==state->chip.gpiodev &&
	       gpio_device_get_desc(gd,pin)==desc && pd && pd->gpio_owner &&
	       !pd->mux_owner;
}
/* Reconcile the native provider's cache only from a verified, supported
 * snapshot. Direct gpiolib GPIO direction calls for these PMIC pads would
 * overwrite a whole cached register set and can select output before the
 * latch; avoid that unsafe generic path. Descriptors remain held throughout
 * and original native state is restored before release. */
static void abc_pmic_sync(struct pmic_gpio_state *state,unsigned int pin,
			  const struct flame_abc_pmic_state *r)
{
	struct pmic_gpio_pad *pad=state->ctrl->desc->pins[pin].drv_data;
	pad->input_enabled=r->mode==0;
	pad->output_enabled=r->mode==1;
	pad->is_enabled=r->enabled;
	pad->power_source=r->vin;
	pad->pullup=r->pull;
	pad->function=0;
	pad->dtest_buffer=0;
	pad->out_value=0;
	pad->analog_pass=false;
	pad->buffer_type=(r->drive>>4)&3;
	pad->strength=r->drive&3;
}
/* No operation may enable an output based on a stale earlier proof.
 * Re-read ALL exact fields immediately before and after every mutation.
 * An error may have applied its own write, so rollback rereads actual
 * state and accepts only original/target known intermediate encodings. */
static int abc_pmic_step(struct pmic_gpio_state *s,unsigned int pin,
			  struct flame_abc_pmic_state *working,
			  u8 off,u8 mask,u8 value)
{
	struct flame_abc_pmic_state actual;
	int ret=abc_pmic_read_fields(s,pin,&actual);
	if (ret) return ret;
	if (!abc_pmic_equal(working,&actual)) return -EPROTO;
	switch (off) {
	case 0x40: working->mode=value;break;
	case 0x41: working->vin=value;break;
	case 0x42: working->pull=value;break;
	case 0x46:
		working->enabled=!!value;working->status=0;break;
	default: return -EINVAL;
	}
	ret=abc_pmic_write_field(s,pin,off,mask,value);
	if (ret) return ret;
	ret=abc_pmic_read_fields(s,pin,&actual);
	return ret?ret:abc_pmic_equal(working,&actual)?0:-EPROTO;
}
static int abc_pmic_change(struct device *provider,struct gpio_desc *desc,
			    unsigned int pin,
			    const struct flame_abc_pmic_state *old,bool restore)
{
	struct pmic_gpio_state *s=abc_pmic_provider(provider);
	struct flame_abc_pmic_state before,after,target,working;
	bool perst=pin==1;
	int ret;

	if (!s || (pin!=1 && pin!=10)) return -ENODEV;
	ret=abc_pmic_admissible(old,perst);
	if (ret) return ret;
	if (!mutex_trylock(&s->ctrl->mutex)) return -EBUSY;
	if (!abc_pmic_claimed(s,desc,pin)) {ret=-EBUSY;goto out;}
	ret=abc_pmic_read_fields(s,pin,&before);
	if (ret) goto out;
	if (restore ? !abc_pmic_intermediate(old,&before,perst) :
	    !abc_pmic_equal(old,&before)) {ret=-EPROTO;goto out;}
	target=restore?*old:abc_pmic_target(*old,perst);
	working=before;
	/* On restoring a disabled original, disable first. On restoring
	 * original reset input, release output mode first, powered-off only.
	 * Never enable an unknown source or switch a high output.
	 * Enabling the stock target happens only after mode/pull/VIN safe.
	 * READY is always input: changing VIN cannot drive its signal. */
	if (before.enabled && !target.enabled) {
		ret=abc_pmic_step(s,pin,&working,0x46,0x80,0);
		if (ret) goto out;
	}
	if (before.mode==1 && target.mode==0) {
		ret=abc_pmic_step(s,pin,&working,0x40,3,0);
		if (ret) goto out;
	}
	if (before.vin!=target.vin) {
		ret=abc_pmic_step(s,pin,&working,0x41,7,target.vin);
		if (ret) goto out;
	}
	if (before.pull!=target.pull) {
		ret=abc_pmic_step(s,pin,&working,0x42,7,target.pull);
		if (ret) goto out;
	}
	if (before.mode==0 && target.mode==1) {
		ret=abc_pmic_step(s,pin,&working,0x40,3,1);
		if (ret) goto out;
	}
	if (!before.enabled && target.enabled) {
		ret=abc_pmic_step(s,pin,&working,0x46,0x80,0x80);
		if (ret) goto out;
	}
	ret=abc_pmic_read_fields(s,pin,&after);
	if (ret) goto out;
	if (!abc_pmic_equal(&target,&after)) {ret=-EPROTO;goto out;}
	abc_pmic_sync(s,pin,&after);
out:
	mutex_unlock(&s->ctrl->mutex);
	return ret;
}
int flame_abc_pmic_prepare(struct device *provider,struct gpio_desc *desc,
			    unsigned int pin,const struct flame_abc_pmic_state *old)
{
	return abc_pmic_change(provider,desc,pin,old,false);
}
int flame_abc_pmic_restore(struct device *provider,struct gpio_desc *desc,
			    unsigned int pin,const struct flame_abc_pmic_state *old)
{
	return abc_pmic_change(provider,desc,pin,old,true);
}
#endif
