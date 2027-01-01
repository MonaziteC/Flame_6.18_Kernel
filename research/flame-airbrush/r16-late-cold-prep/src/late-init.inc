static struct kobj_attribute abc_preflight=__ATTR(preflight,0400,preflight_show,NULL);
static struct kobj_attribute abc_pin_state=__ATTR(pin_state,0400,pin_state_show,NULL);
static struct kobj_attribute abc_identify=__ATTR(identify,0200,NULL,identify_store);
static struct kobj_attribute abc_result=__ATTR(result,0444,result_show,NULL);
static struct attribute *abc_attrs[]={
	&abc_preflight.attr,&abc_pin_state.attr,&abc_identify.attr,&abc_result.attr,NULL
};
static const struct attribute_group abc_group={.attrs=abc_attrs};
static struct kobject *abc_kobj;
static int __init cold_init(void)
{
	int ret;
	/* Normal/dormant DT has no late-id marker/immutable template: no
	 * sysfs interface and no I2C driver/child/managed link whatsoever. */
	if (!flame_abc_variant_enabled()) return 0;
	ret=i2c_add_driver(&flame_cold_driver);
	if (ret) return ret;
	abc_kobj=kobject_create_and_add("flame_abc_cold",kernel_kobj);
	if (!abc_kobj) {ret=-ENOMEM;goto remove;}
	ret=sysfs_create_group(abc_kobj,&abc_group);
	if (!ret) return 0;
	kobject_put(abc_kobj);
remove:
	i2c_del_driver(&flame_cold_driver);
	return ret;
}
device_initcall(cold_init);
