// SPDX-License-Identifier: GPL-2.0-only
/*
 * Disabled-by-default research variant. The only hardware action is the
 * stock S2MPG01 PON handshake and two fixed byte-data reads on exact owner
 * I2C addr 0x66. No PCI enable, regulator programming, FW, DDR or DMA.
 */
#include <linux/atomic.h>
#include <linux/capability.h>
#include <linux/cred.h>
#include <linux/device.h>
#include <linux/delay.h>
#include <linux/gpio/consumer.h>
#include <linux/gpio/driver.h>
#include <linux/i2c.h>
#include <linux/iopoll.h>
#include <linux/module.h>
#include <linux/of.h>
#include <linux/of_platform.h>
#include <linux/platform_device.h>
#include <linux/regmap.h>
#include <linux/slab.h>
#include <linux/pm_runtime.h>
#include "flame-abc-lease.h"
#include "cold-seq.h"

#ifdef MODULE
#error "Only built-in cold-ID owner"
#endif
#define QUP "/soc@0/geniqup@cc0000"
#define SE QUP "/i2c@c84000"
#define ID SE "/s2mpg01-id@66"
#define SPMI "/soc@0/spmi@c440000"
#define PM SPMI "/pmic@4"
#define READY PM "/gpio@c000"
#define TLMM "/soc@0/pinctrl@3100000"
#define PCIE "/soc@0/pcie@1c08000"
#define PCIEPHY "/soc@0/phy@1c0e000"
#define PROFILE "/airbrush-profile"
static atomic_t spent=ATOMIC_INIT(0);
static DEFINE_MUTEX(result_lock);
static int result=-ENODATA;
static bool fault; /* irrecoverable until reboot; no retry */
static const char *stage="not-attempted";
struct cold {
	struct i2c_client *c;
	struct device *t, *r;
	struct regmap *map;
	struct gpio_desc *pon, *ready, *perst;
	/* supplier module ref only on uncertain rollback, no adapter ref */
	struct module *geni_owner;
};
static bool same(const struct device *d,const char *p)
{
	struct device_node *n=of_find_node_by_path(p);
	bool ok=n && d && d->of_node==n;
	of_node_put(n); return ok;
}
static bool named(const struct device *d,const char *s)
{
	return d && d->driver && !strcmp(d->driver->name,s);
}
static struct device *get_platform(const char *path)
{
	struct device_node *n=of_find_node_by_path(path);
	struct platform_device *p=n ? of_find_device_by_node(n) : NULL;
	of_node_put(n);
	return p ? &p->dev : NULL; /* caller put_device */
}
static bool desc_is(struct gpio_desc *p,struct device *d,unsigned int off,bool active_low)
{
	struct gpio_device *g;
	struct device *dev;
	if (IS_ERR_OR_NULL(p)) return false;
	g=gpiod_to_gpio_device(p);
	if (IS_ERR_OR_NULL(g)) return false;
	dev=gpio_device_to_device(g);
	return dev && dev->parent==d && gpio_device_get_desc(g,off)==p &&
		gpiod_is_active_low(p)==active_low;
}
static bool disabled(const char *path,bool legacy)
{
	struct device_node *n=of_find_node_by_path(path);
	bool ok=n && !of_device_is_available(n) &&
		(!legacy || !of_property_read_bool(n,"google,abc-manual-id"));
	of_node_put(n); return ok;
}
/* Only exact, non-read-clear status/config locations from ACK
 * pinctrl-spmi-gpio. No raw arbitrary register API, no write. */
static int field(struct cold *x,u16 base,u8 off,u8 mask,u8 expected)
{
	unsigned int v;
	int ret=regmap_read_bypassed(x->map,base+off,&v);
	return ret ? ret : (v&mask)==expected ? 0 : -EPROTO;
}
static int live_gpio(struct cold *x,u16 base,bool output)
{
	unsigned int kind;
	int ret=field(x,base,4,0xff,0x10);
	if (ret) return ret;
	ret=regmap_read_bypassed(x->map,base+5,&kind);
	if(ret) return ret;
	/* Support only stock LV/MV families with known fields. GPIO11 VIN1
	 * deliberately refuses LV without VIN1. PERST GPIO2: latch low in
	 * normal output. Not advertised as a physical voltage measurement. */
	if (kind<0x10 || kind>0x13 || (!output && kind==0x10)) return -EOPNOTSUPP;
	if ((ret=field(x,base,0x40,3,output?1:0)) ||
	    (ret=field(x,base,0x44,0x8f,0)) || /* normal, non-inverted output */
	    (ret=field(x,base,0x46,0x80,0x80)) ||
	    (ret=field(x,base,0x43,0x87,0))) return ret;
	if (!output && ((ret=field(x,base,0x41,7,1)) ||
			(ret=field(x,base,0x42,7,5)))) return ret;
	if (output) {
		unsigned int vin, drive;
		unsigned int sources=kind==0x10?1:kind==0x13?3:2;
		/* OEM reset pin selects bias pull-down, but specifies no VIN
		 * or drive. Require a supported source, actual CMOS output,
		 * nonzero strength and OEM pull-down; still a latch, not a
		 * qualification of physical reset voltage. */
		ret=regmap_read_bypassed(x->map,base+0x41,&vin); if(ret) return ret;
		ret=regmap_read_bypassed(x->map,base+0x45,&drive); if(ret) return ret;
		if((vin&7)>=sources || (drive&0x30) || !(drive&3)) return -EPROTO;
		ret=field(x,base,0x42,7,4); if(ret) return ret;
		ret=field(x,base,0x10,1,0); if(ret) return ret;
	}
	return 0;
}
static int ready_sample(struct cold *x)
{
	unsigned int v;
	int ret=live_gpio(x,0xc100,true);
	if (ret) return ret;
	ret=live_gpio(x,0xca00,false);
	if (ret) return ret;
	ret=regmap_read_bypassed(x->map,0xca10,&v);
	return ret ? ret : !!(v&1);
}
static int before(void *ctx)
{
	struct cold *x=ctx;
	int ret=flame_abc_pon_is(x->t,0);
	if (ret) return ret;
	ret=ready_sample(x);
	return ret<0?ret:ret?-EBUSY:0;
}
static int setpon(void *ctx,bool on)
{
	struct cold *x=ctx;
	int ret=gpiod_direction_output(x->pon,on);
	if (ret) return ret;
	return flame_abc_pon_is(x->t,on);
}
static int ready_line(struct cold *x)
{
	unsigned int v;
	int ret=regmap_read_bypassed(x->map,0xca10,&v);
	return ret?ret:!!(v&1);
}
static int waitready(void *ctx,bool on)
{
	struct cold *x=ctx;
	int v,ret;
	if(on) msleep(2);
	ret=read_poll_timeout(ready_line,v,v<0 || v==on,100,
				 on ? 15000 : 1000000,false,x);
	if(ret) return ret;
	if(v<0) return v;
	v=ready_sample(x);
	if(v<0) return v;
	if(v!=on) return -EIO;
	return flame_abc_pon_is(x->t,on);
}
static int chipid(void *ctx)
{
	struct cold *x=ctx;
	union i2c_smbus_data d={};
	int ret=__i2c_smbus_xfer(x->c->adapter,x->c->addr,0,I2C_SMBUS_READ,
			0x00,I2C_SMBUS_BYTE_DATA,&d);
	return ret<0?ret:ret?-EIO:d.byte;
}
static void gap(void *ctx){ usleep_range(200,300); }
static const struct cold_ops ops={before,setpon,waitready,chipid,gap};

static int perform(struct i2c_client *c,bool passive)
{
	struct cold x={.c=c};
	struct device *ctrl=c->adapter->dev.parent,*wrapper=ctrl?ctrl->parent:NULL;
	struct device *bank=NULL,*arb=NULL,*locks[7];
	int n=0,ret=-ENODEV;
	u32 base;
	bool powered=false,pm=false,bus=false,module=false;
	u8 val;
	stage="exact-owner";
	if (!same(&c->dev,ID) || !same(&c->adapter->dev,SE) ||
	    !same(ctrl,SE) || !same(wrapper,QUP) || c->addr!=0x66 ||
	    c->flags || !disabled(PCIE,true) || !disabled(PCIEPHY,false) ||
	    !disabled(PROFILE,false)) return -ENODEV;
	stage="pio-transport";
	if (!of_property_read_bool(ctrl->of_node,"google,flame-abc-pio-only"))
		return -EOPNOTSUPP;
	stage="gpio-suppliers";
	x.t=get_platform(TLMM); x.r=get_platform(READY);
	if (!x.t || !x.r) goto out;
	bank=get_device(x.r->parent);
	/* SPMI core may insert controller device level; identify actual
	 * platform arbiter via named OF lookup and verify real ancestry. */
	arb=get_platform(SPMI);
	if (!bank || !arb || !same(bank,PM)) goto out;
	{
		struct device *d=bank;
		while (d && d!=arb) d=d->parent;
		if (!d) goto out;
	}
	stage="provider-serialization";
	locks[0]=wrapper; locks[1]=ctrl; locks[2]=arb; locks[3]=bank;
	locks[4]=x.r; locks[5]=x.t; locks[6]=&c->dev;
	for (; n<ARRAY_SIZE(locks);n++)
		if (!device_trylock(locks[n])) {ret=-EBUSY; goto out;}
	stage="supplier-identity";
	if (!named(wrapper,"geni_se_qup") || !named(ctrl,"geni_i2c") ||
	    strcmp(c->adapter->name,"Geni-I2C Flame cold PIO") ||
	    !named(arb,"spmi_pmic_arb") || !named(bank,"pmic-spmi") ||
	    !named(x.r,"qcom-spmi-gpio") || !named(x.t,"sm8150-pinctrl") ||
	    !named(&c->dev,"flame_abc_cold_id") ||
	    wrapper->driver->owner || arb->driver->owner || bank->driver->owner ||
	    x.r->driver->owner || x.t->driver->owner ||
	    of_property_read_u32(x.r->of_node,"reg",&base) || base!=0xc000)
		goto out;
	stage="supplier-graph";
	ret=flame_abc_supplier_graph_check(locks,n);
	if (ret) goto out;
	/* Only the GENI external module may be unloadable; hold its reference
	 * through transaction and, on fault, until reboot. No adapter reference
	 * retained if rollback becomes uncertain. */
	stage="supplier-reference";
	ret=-ENODEV;
	x.geni_owner=ctrl->driver->owner;
	if (!try_module_get(x.geni_owner)) goto out;
	module=true;
	x.map=dev_get_regmap(bank,NULL);
	if (!x.map || regmap_get_device(x.map)!=bank) goto out;
	/* Read actual stock config PRIOR to any GPIO request (ASIS can
	 * still request pinmux). Do not repair unknown electrical settings. */
	stage="pon-cold-config";
	ret=flame_abc_pon_is(x.t,0); if (ret) goto out;
	stage="perst-low-latch";
	ret=live_gpio(&x,0xc100,true); if (ret) goto out;
	stage="ready-stock-config";
	ret=live_gpio(&x,0xca00,false); if (ret) goto out;
	stage="ready-cold-line";
	ret=ready_sample(&x); if (ret) {ret=ret<0?ret:-EBUSY;goto out;}
	stage="cold-electrical-precheck";
	if(passive) goto out;
	stage="exclusive-gpio-claim";
	x.pon=gpiod_get(&c->dev,"pon",GPIOD_ASIS);
	/* TLMM mux request can synchronize an output latch from pad state
	 * even for GPIOD_ASIS. Recheck immediately. Never drive a wrong
	 * descriptor and never release a proven-owned potentially active PON. */
	if (!desc_is(x.pon,x.t,29,false)) {
		if (!IS_ERR_OR_NULL(x.pon)) gpiod_put(x.pon);
		x.pon=NULL;
		powered=before(&x)!=0;
		ret=-EBUSY; goto out;
	}
	ret=flame_abc_pon_is(x.t,0);
	if (ret) {powered=true; goto out;}
	x.ready=gpiod_get(&c->dev,"ready",GPIOD_ASIS);
	x.perst=gpiod_get(&c->dev,"perst",GPIOD_ASIS);
	if (!desc_is(x.ready,x.r,10,false) || !desc_is(x.perst,x.r,1,true)) {
		if (!IS_ERR_OR_NULL(x.ready) && !desc_is(x.ready,x.r,10,false)) {
			gpiod_put(x.ready);x.ready=NULL;
		}
		if (!IS_ERR_OR_NULL(x.perst) && !desc_is(x.perst,x.r,1,true)) {
			gpiod_put(x.perst);x.perst=NULL;
		}
		powered=before(&x)!=0;
		ret=-EBUSY; goto out;
	}
	stage="cold-after-claim";
	ret=before(&x); if (ret) {powered=true; goto out;}
	stage="exclusive-adapter";
	if (c->adapter->retries ||
	    !i2c_check_functionality(c->adapter,I2C_FUNC_SMBUS_READ_BYTE_DATA) ||
	    !i2c_trylock_bus(c->adapter,I2C_LOCK_SEGMENT)) {ret=-EBUSY; goto out;}
	bus=true;
	/* Controller is allowed to resume its own clock resources, before
	 * PON. ACTIVE verified by FIFO-only GENI patch before any transfer. */
	stage="controller-resume";
	ret=pm_runtime_resume_and_get(ctrl);
	if (ret<0) goto out;
	pm=true;
	stage="pon-read-rollback";
	ret=cold_once(&ops,&x,&powered,&val);
	if (!ret) {stage="cold-restored";ret=val;}
out:
	/* Last cold assertion after any GPIO-owning operation, including
	 * pre-read failure or failed adapter contention. If drift occurs,
	 * quarantine rather than free a possibly powered resource. */
	if (!powered && !IS_ERR_OR_NULL(x.pon) && before(&x)) {
		powered=true;
		stage="cold-proof-lost";
		ret=-EIO;
	}
	if (pm) pm_runtime_put_autosuspend(ctrl);
	if (bus) i2c_unlock_bus(c->adapter,I2C_LOCK_SEGMENT);
	if (!powered) {
		if(!IS_ERR_OR_NULL(x.perst)) gpiod_put(x.perst);
		if(!IS_ERR_OR_NULL(x.ready)) gpiod_put(x.ready);
		if(!IS_ERR_OR_NULL(x.pon)) gpiod_put(x.pon);
		if(module) module_put(x.geni_owner);
	}
	/* On uncertain power-off retain claimed GPIO+module; no client or
	 * adapter ref held. Exact static provider guard blocks detach and
	 * suspend, not permanent device mutexes or I2C core refs. */
	fault=powered;
	while(n) device_unlock(locks[--n]);
	put_device(arb);put_device(bank);put_device(x.r);put_device(x.t);
	return ret;
}
static ssize_t identify_store(struct device *dev,struct device_attribute *attr,
			      const char *buf,size_t count)
{
	int ret;
	if (!uid_eq(current_euid(),GLOBAL_ROOT_UID) || !capable(CAP_SYS_ADMIN)) return -EPERM;
	if (!sysfs_streq(buf,"identify-cold-once")) return -EINVAL;
	if (!mutex_trylock(&result_lock)) return -EBUSY;
	ret=flame_abc_lease_enter(); if (ret) goto out;
	if(atomic_cmpxchg(&spent,0,1)) ret=-EALREADY;
	else { result=perform(to_i2c_client(dev),false); ret=result; }
	flame_abc_lease_exit(fault);
out:
	mutex_unlock(&result_lock);
	return ret<0?ret:count;
}
static ssize_t result_show(struct device *dev,struct device_attribute *a,char *buf)
{
	ssize_t n;
	mutex_lock(&result_lock);
	if(fault) n=sysfs_emit(buf,"quarantined %d stage=%s\n",result,stage);
	else if(result<0) n=sysfs_emit(buf,"unverified %d stage=%s\n",result,stage);
	else n=sysfs_emit(buf,"pmic-revision-observed 0x%02x and cold-restored\n",result);
	mutex_unlock(&result_lock); return n;
}
/* Only live GPIO/config reads and controller metadata. No PON or GPIO get.
 * Separate preflight enables physical eligibility without spending one-shot. */
static ssize_t preflight_show(struct device *dev,struct device_attribute *a,char *buf)
{
	int ret;
	const char *saved,*obs;
	if (!uid_eq(current_euid(),GLOBAL_ROOT_UID) || !capable(CAP_SYS_ADMIN)) return -EPERM;
	if (!mutex_trylock(&result_lock)) return -EBUSY;
	ret=flame_abc_lease_enter();
	if (ret) {mutex_unlock(&result_lock);return ret;}
	if (atomic_read(&spent)) {flame_abc_lease_exit(fault);mutex_unlock(&result_lock);return -EALREADY;}
	saved=stage;
	ret=perform(to_i2c_client(dev),true);
	obs=stage;
	stage=saved;
	flame_abc_lease_exit(fault);
	mutex_unlock(&result_lock);
	return sysfs_emit(buf,"preflight %d stage=%s\n",ret,obs);
}
static DEVICE_ATTR_ADMIN_RO(preflight);
static DEVICE_ATTR_WO(identify);
static DEVICE_ATTR_RO(result);
static struct attribute *cold_attrs[]={&dev_attr_preflight.attr,&dev_attr_identify.attr,&dev_attr_result.attr,NULL};
ATTRIBUTE_GROUPS(cold);
static int add_gpio_link(struct device *c,const char *path)
{
	struct device *s=get_platform(path);
	struct device_link *link;
	if (!s) return -EPROBE_DEFER;
	if (!device_is_bound(s)) {put_device(s);return -EPROBE_DEFER;}
	link=device_link_add(c,s,DL_FLAG_AUTOREMOVE_CONSUMER);
	put_device(s);
	return link?0:-EPROBE_DEFER;
}
static int cold_probe(struct i2c_client *c)
{
	int ret;
	/* DT opt-in only, no GPIO/PMIC/PON activity. No different product,
	 * no old global identify interface. Exact OF mutation guard is required. */
	if (IS_ENABLED(CONFIG_OF_OVERLAY) ||
	    IS_ENABLED(CONFIG_MODULE_FORCE_UNLOAD) ||
	    !of_machine_is_compatible("google,floral-sm8150") ||
	    !same(&c->dev,ID) || c->addr!=0x66)
		return -EOPNOTSUPP;
	if (strcmp(c->adapter->name,"Geni-I2C Flame cold PIO"))
		return -EOPNOTSUPP;
	ret=add_gpio_link(&c->dev,READY);
	if (ret) return ret;
	ret=add_gpio_link(&c->dev,TLMM);
	if (ret) return ret;
	return add_gpio_link(&c->dev,SPMI);
}
static const struct of_device_id of_ids[]={
	{.compatible="google,flame-s2mpg01-cold-id"},{}
};
static struct i2c_driver flame_cold_driver={
	.probe=cold_probe,
	.driver={.name="flame_abc_cold_id",.of_match_table=of_ids,.dev_groups=cold_groups}
};
builtin_i2c_driver(flame_cold_driver);
