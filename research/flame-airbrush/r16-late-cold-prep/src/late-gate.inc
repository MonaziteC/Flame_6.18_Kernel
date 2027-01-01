/* The DT client is disabled at every boot. Read-only preflight works
 * without registering any I2C client/managed link. Only the exact
 * root one-shot below creates the actual reserved-address owner, and
 * destroys it after verified cold restore. Quarantine alone retains it.
 * Outer result lock + existing lease cover binding, physical op, removal. */
static struct i2c_adapter *late_adapter(void)
{
	struct device_node *np=of_find_node_by_path(SE);
	struct i2c_adapter *a=np?of_find_i2c_adapter_by_node(np):NULL;
	of_node_put(np);
	return a; /* device reference; caller put_device */
}
/* No default-pinctrl/PM domain/regulator/IRQ or extra property can
 * sneak in via device_add. Exact phandles/flags also checked locally;
 * host still pins the entire candidate DT independently. */
static bool late_gpio_property(struct device_node *np,const char *name,
			        const char *path,u32 line,u32 flags)
{
	struct of_phandle_args args;
	struct device_node *p;
	bool ok;
	if (of_property_count_u32_elems(np,name)!=3 ||
	    of_parse_phandle_with_args(np,name,"#gpio-cells",0,&args))
		return false;
	p=of_find_node_by_path(path);
	ok=p && args.np==p && args.args_count==2 &&
	   args.args[0]==line && args.args[1]==flags;
	of_node_put(p);of_node_put(args.np);
	return ok;
}
static bool late_template(struct device_node *np)
{
	const char *v;
	struct property *pr;
	u32 reg;
	if (!np || of_get_child_count(np) ||
	    of_property_count_strings(np,"compatible")!=1 ||
	    of_property_read_string(np,"compatible",&v) ||
	    strcmp(v,"google,flame-s2mpg01-cold-id") ||
	    of_property_read_string(np,"status",&v) || strcmp(v,"disabled") ||
	    of_property_count_u32_elems(np,"reg")!=1 ||
	    of_property_read_u32(np,"reg",&reg) || reg!=0x66)
		return false;
	for_each_property_of_node(np,pr) {
		const char *n=pr->name;
		if (!strcmp(n,"compatible") || !strcmp(n,"status") ||
		    !strcmp(n,"reg") || !strcmp(n,"pon-gpios") ||
		    !strcmp(n,"intb-gpios") || !strcmp(n,"ready-gpios") ||
		    !strcmp(n,"perst-gpios"))
			continue;
		/* OF core may synthesize name; it is not a behavior property. */
		if (!strcmp(n,"name") && !of_property_read_string(np,"name",&v) &&
		    !strcmp(v,"s2mpg01-id")) continue;
		return false;
	}
	return late_gpio_property(np,"pon-gpios",TLMM,29,0) &&
	       late_gpio_property(np,"intb-gpios",TLMM,41,0) &&
	       late_gpio_property(np,"ready-gpios",READY,11,0) &&
	       late_gpio_property(np,"perst-gpios",READY,2,1);
}
static bool late_unowned_template(void)
{
	struct device_node *np=of_find_node_by_path(ID);
	struct i2c_client *c;
	bool ok=late_template(np);
	if (ok) {
		c=of_find_i2c_device_by_node(np);
		if (c) {put_device(&c->dev);ok=false;}
	}
	of_node_put(np);
	return ok;
}
static int passive_snapshot(struct prep_snapshot *o)
{
	struct i2c_adapter *a=late_adapter();
	int ret;
	snapshot_init(o);
	if (!a) {stage="late-adapter-absent";return -ENODEV;}
	if (!late_unowned_template()) {stage="late-template-not-unowned";ret=-EPROTO;}
	else ret=perform(a,NULL,true,o,NULL);
	put_device(&a->dev);
	return ret;
}
static struct i2c_client *late_bind(struct i2c_adapter *a,struct module **owner)
{
	struct device *ctrl=a->dev.parent;
	struct device_node *np;
	struct i2c_client *c;
	struct i2c_board_info bi={I2C_BOARD_INFO("flame_abc_cold_id",0x66)};
	int ret=-ENODEV;

	stage="late-bind-exact-template";
	if (!flame_abc_variant_enabled() || !same(&a->dev,SE) ||
	    !same(ctrl,SE) || strcmp(a->name,"Geni-I2C Flame late FIFO"))
		return ERR_PTR(ret);
	np=of_find_node_by_path(ID);
	if (!np) return ERR_PTR(ret);
	if (np->parent!=ctrl->of_node || !late_template(np) ||
	    !late_unowned_template())
		goto out;
	if (!device_trylock(ctrl)) {ret=-EBUSY;goto out;}
	/* A temporary separate module ref covers device_register + eventual
	 * unregister. Active lease, frozen OF and verified static supplier
	 * graph prevent ordinary detach. No controller lock through core
	 * device_add/probe (that could reacquire locks). */
	if (named(ctrl,"geni_i2c") && ctrl->driver->owner &&
	    try_module_get(ctrl->driver->owner))
		*owner=ctrl->driver->owner;
	device_unlock(ctrl);
	if (!*owner) goto out;
	bi.fwnode=of_fwnode_handle(np);
	stage="late-bind-address-owner";
	WRITE_ONCE(late_activating,true);
	c=i2c_new_client_device(a,&bi);
	WRITE_ONCE(late_activating,false);
	if (IS_ERR(c)) {ret=PTR_ERR(c);goto out;}
	/* Force synchronous driver probe; a failed/deferred probe must not
	 * leave a client for automatic later activation. No probing address,
	 * no hardware transaction occurs in new-client/our metadata probe. */
	if (!device_is_bound(&c->dev) || !named(&c->dev,"flame_abc_cold_id") ||
	    !same(&c->dev,ID)) {
		i2c_unregister_device(c);
		ret=-ENODEV;
		goto out;
	}
	of_node_put(np);
	return c;
out:
	of_node_put(np);
	return ERR_PTR(ret);
}
static ssize_t identify_store(struct kobject *k,struct kobj_attribute *at,
			      const char *buf,size_t count)
{
	struct i2c_adapter *a=NULL;
	struct i2c_client *c=NULL;
	struct module *owner=NULL;
	struct prep_snapshot o,post;
	bool prebind_valid=false;
	const char *saved;
	int ret,check;
	if (!uid_eq(current_euid(),GLOBAL_ROOT_UID) || !capable(CAP_SYS_ADMIN)) return -EPERM;
	if (!sysfs_streq(buf,"identify-cold-once")) return -EINVAL;
	if (!mutex_trylock(&result_lock)) return -EBUSY;
	ret=flame_abc_lease_enter(); if (ret) goto out;
	if (atomic_cmpxchg(&spent,0,1)) {ret=-EALREADY;goto done;}
	stage="late-adapter-absent";
	a=late_adapter();
	if (!a) {ret=-ENODEV;goto finish;}
	if (!late_unowned_template()) {stage="late-template-not-unowned";ret=-EPROTO;goto finish;}
	ret=perform(a,NULL,true,&o,NULL);
	if (ret) goto finish;
	prebind_valid=true;
	c=late_bind(a,&owner);
	if (IS_ERR(c)) {ret=PTR_ERR(c);c=NULL;goto finish;}
	/* Revalidate complete supplier graph, exact original physical state,
	 * all claims and low-only preparation after actual owner creation. */
	ret=perform(a,c,false,NULL,&o);
finish:
	if (c && !fault)
		i2c_unregister_device(c);
	if (prebind_valid && !fault) {
		/* Independent before-bind vs after-teardown proof (also failed
		 * creation). Device link/pinctrl release cannot silently drift.
		 * Restore the original stage if actual state remains identical. */
		saved=stage;
		check=passive_snapshot(&post);
		if (check || !snapshot_same(&o,&post)) {
			fault=true;
			stage="late-teardown-original-state-lost";
			ret=check?check:-EPROTO;
			/* On teardown drift keep the separate GENI module pin;
			 * no asserted claim that the removed client is retained. */
			owner=NULL;
		} else stage=saved;
	}
	/* If fault during physical/claim op, perform() intentionally retains
	 * its own module ref and legitimately claimed descriptors. Never
	 * unregister an uncertain owner. No adapter ref retained. */
	if (owner) module_put(owner);
	if (a) put_device(&a->dev);
	result=ret;
done:
	flame_abc_lease_exit(fault);
out:
	mutex_unlock(&result_lock);
	return ret<0?ret:count;
}
static ssize_t result_show(struct kobject *k,struct kobj_attribute *a,char *buf)
{
	ssize_t n;
	mutex_lock(&result_lock);
	if(fault) n=sysfs_emit(buf,"quarantined %d stage=%s\n",result,stage);
	else if(result<0) n=sysfs_emit(buf,"unverified %d stage=%s\n",result,stage);
	else n=sysfs_emit(buf,"pmic-revision-observed 0x%02x and cold-restored\n",result);
	mutex_unlock(&result_lock);
	return n;
}
static ssize_t preflight_show(struct kobject *k,struct kobj_attribute *a,char *buf)
{
	struct prep_snapshot o;
	int ret;
	const char *saved,*obs;
	if (!uid_eq(current_euid(),GLOBAL_ROOT_UID) || !capable(CAP_SYS_ADMIN)) return -EPERM;
	if (!mutex_trylock(&result_lock)) return -EBUSY;
	ret=flame_abc_lease_enter();
	if (ret) {mutex_unlock(&result_lock);return ret;}
	if (atomic_read(&spent)) {
		flame_abc_lease_exit(fault);mutex_unlock(&result_lock);return -EALREADY;
	}
	saved=stage;
	ret=passive_snapshot(&o);
	obs=stage;stage=saved;
	flame_abc_lease_exit(fault);
	mutex_unlock(&result_lock);
	return sysfs_emit(buf,"preflight %d stage=%s\n",ret,obs);
}
