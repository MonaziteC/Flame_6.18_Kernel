#!/usr/bin/env python3
"""Research-only exact R15 source overlay; not a build or device tool."""
from pathlib import Path
import argparse,difflib,hashlib
root=Path(__file__).resolve().parent
arg=argparse.ArgumentParser();arg.add_argument('--ack',type=Path,required=True);L=arg.parse_args().ack.resolve()
S=root/'src'; out=root/'modified'; records={}
def get(r): return (L/r).read_text()
def put(r,old,new):
    assert old!=new
    records[r]=(old,new)
    p=out/r;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(new)
def mod(r,new): put(r,get(r),new)
def once(s,a,b):
    assert s.count(a)==1,a
    return s.replace(a,b)
r='include/linux/flame-abc-lease.h';s=get(r)
s=once(s,'struct device_node;', '''struct device_node;
struct gpio_desc;
struct i2c_adapter;
struct i2c_msg;
struct flame_abc_pon_state {
	u8 mux,oe,pull,drive,latch,sample;
};
struct flame_abc_pmic_state {
	u8 type,kind,mode,vin,pull,dtest,src,drive,enabled,status;
};''')
s=once(s,'int flame_abc_pon_is(struct device *provider, unsigned int active);', '''bool flame_abc_variant_enabled(void);
bool flame_abc_id_xfer_allowed(struct i2c_adapter *,struct i2c_msg *,int);
int flame_abc_pon_is(struct device *provider, unsigned int active);
int flame_abc_pon_snapshot(struct device *,struct flame_abc_pon_state *);
int flame_abc_pon_prepare(struct device *,struct gpio_desc *,const struct flame_abc_pon_state *);
int flame_abc_pon_restore(struct device *,struct gpio_desc *,const struct flame_abc_pon_state *);
int flame_abc_intb_snapshot(struct device *,struct flame_abc_pon_state *);
int flame_abc_intb_prepare(struct device *,struct gpio_desc *,const struct flame_abc_pon_state *);
int flame_abc_intb_restore(struct device *,struct gpio_desc *,const struct flame_abc_pon_state *);
int flame_abc_pmic_snapshot(struct device *,unsigned int,struct flame_abc_pmic_state *);
int flame_abc_pmic_prepare(struct device *,struct gpio_desc *,unsigned int,const struct flame_abc_pmic_state *);
int flame_abc_pmic_restore(struct device *,struct gpio_desc *,unsigned int,const struct flame_abc_pmic_state *);''')
s=once(s,"#else\nstatic inline int flame_abc_venus_claim_once", "#else\nstatic inline bool flame_abc_id_xfer_allowed(struct i2c_adapter *a,struct i2c_msg *m,int n) { return false; }\nstatic inline int flame_abc_venus_claim_once")
mod(r,s);put('include/linux/flame-abc-cold-prep.h','',(S/'cold-prep.h').read_text())
r='drivers/pinctrl/qcom/pinctrl-msm.c';s=get(r)
s=s[:s.index('/* Exact stock GPIO29 state, native provider register and lock access only.')]
s=once(s,'#include <linux/gpio/driver.h>','#include <linux/gpio/driver.h>\n#include <linux/gpio/consumer.h>')
s=once(s,'#include <linux/flame-abc-lease.h>','#include <linux/flame-abc-lease.h>\n#include <linux/flame-abc-cold-prep.h>')
mod(r,s+(S/'pon-provider.inc').read_text())
r='drivers/pinctrl/qcom/pinctrl-spmi-gpio.c';s=get(r)
s=once(s,'#include <linux/gpio/driver.h>','#include <linux/gpio/driver.h>\n#include <linux/gpio/consumer.h>\n#include <linux/flame-abc-lease.h>\n#include <linux/flame-abc-cold-prep.h>')
mod(r,s+'\n'+(S/'pmic-provider.inc').read_text())
r='drivers/i2c/flame-cold-id/cold-id.c';s=get(r)
s=once(s,'#include "cold-seq.h"','#include "cold-seq.h"\n#include <linux/flame-abc-cold-prep.h>')
s=once(s,'struct gpio_desc *pon, *ready, *perst;','struct gpio_desc *pon, *ready, *perst, *intb;')
s=once(s,'static int perform(struct i2c_client *c,bool passive)', '''struct prep_snapshot {
	struct flame_abc_pon_state pon,intb;
	struct flame_abc_pmic_state perst,ready,fw;
	int pon_rc,intb_rc,perst_rc,ready_rc,fw_rc;
};
static void snapshot_init(struct prep_snapshot *o)
{
	memset(o,0,sizeof(*o));
	o->pon_rc=o->intb_rc=o->perst_rc=o->ready_rc=o->fw_rc=-ENODATA;
}
static void snapshot_all(struct cold *x,struct prep_snapshot *o)
{
	o->pon_rc=flame_abc_pon_snapshot(x->t,&o->pon);
	o->intb_rc=flame_abc_intb_snapshot(x->t,&o->intb);
	o->perst_rc=flame_abc_pmic_snapshot(x->r,1,&o->perst);
	o->ready_rc=flame_abc_pmic_snapshot(x->r,10,&o->ready);
	/* GPIO1 FW_PATCH is state-machine-owned; observe, do not set. */
	o->fw_rc=flame_abc_pmic_snapshot(x->r,0,&o->fw);
}
static int prep_admissible(struct prep_snapshot *o)
{
	int ret;
	stage="pon-cold-plan";
	if (o->pon_rc) return o->pon_rc;
	ret=abc_pon_admissible(&o->pon); if (ret) return ret;
	stage="intb-stock-input-plan";
	if (o->intb_rc) return o->intb_rc;
	ret=abc_intb_admissible(&o->intb); if (ret) return ret;
	stage="perst-low-plan";
	if (o->perst_rc) return o->perst_rc;
	ret=abc_pmic_admissible(&o->perst,true); if (ret) return ret;
	stage="ready-input-plan";
	if (o->ready_rc) return o->ready_rc;
	ret=abc_pmic_admissible(&o->ready,false); if (ret) return ret;
	stage="fw-patch-observed";
	if (o->fw_rc) return o->fw_rc;
	/* Stock PMIC probe does not own this signal. No new state-machine
	 * or firmware action. Refuse unsupported/active-high observed pad. */
	if (o->fw.type!=0x10 || o->fw.kind<0x10 || o->fw.kind>0x13 ||
	    o->fw.mode>1 || o->fw.dtest || o->fw.src ||
	    (o->fw.enabled && o->fw.status))
		return -EPROTO;
	stage="cold-preparation-admissible";
	return 0;
}
static bool snapshot_same(const struct prep_snapshot *a,const struct prep_snapshot *b)
{
	return !b->pon_rc && !b->intb_rc && !b->perst_rc && !b->ready_rc &&
		!b->fw_rc && !memcmp(&a->pon,&b->pon,sizeof(a->pon)) &&
		abc_intb_equal(&a->intb,&b->intb) &&
		abc_pmic_equal(&a->perst,&b->perst) &&
		abc_pmic_equal(&a->ready,&b->ready) &&
		abc_pmic_equal(&a->fw,&b->fw);
}
static bool pon_is_cold_any(struct cold *x)
{
	struct flame_abc_pon_state s;
	return !flame_abc_pon_snapshot(x->t,&s) && !abc_pon_admissible(&s);
}
static int perform(struct i2c_client *c,bool passive,struct prep_snapshot *obs)''')
s=once(s,'struct cold x={.c=c};','struct cold x={.c=c};\n\tstruct prep_snapshot local,check;\n\tbool claims_started=false;\n\tbool pon_prep=false,intb_prep=false,perst_prep=false,ready_prep=false;\n\tint rb=0;')
s=once(s,'\tstage="exact-owner";','\tif (!obs) obs=&local;\n\tsnapshot_init(obs);\n\tstage="exact-owner";')
a=s.index('\t/* Read actual stock config PRIOR to any GPIO request')
b=s.index('\tstage="exclusive-adapter";',a)
s=s[:a]+'''	/* Read ALL exact pads, not just the first failing field. A passive
	 * call performs no GPIO claim, pinmux change or PMIC config write.
	 * An admissible plan is not actual cold stock state or chip identity. */
	snapshot_all(&x,obs);
	ret=prep_admissible(obs);
	if (ret || passive) goto out;
	stage="exclusive-gpio-claim";
	claims_started=true;
	x.pon=gpiod_get(&c->dev,"pon",GPIOD_ASIS);
	if (!desc_is(x.pon,x.t,29,false)) {
		if (!IS_ERR_OR_NULL(x.pon)) {powered=true;gpiod_put(x.pon);}
		x.pon=NULL;
		powered|=!pon_is_cold_any(&x);
		ret=-EBUSY; goto out;
	}
	/* First request can synchronize a hardware latch from pad sample.
	 * No later action if the original cold state changed. */
	if (flame_abc_pon_snapshot(x.t,&check.pon) ||
	    memcmp(&obs->pon,&check.pon,sizeof(obs->pon))) {
		powered=true; ret=-EPROTO; goto out;
	}
	x.ready=gpiod_get(&c->dev,"ready",GPIOD_ASIS);
	x.perst=gpiod_get(&c->dev,"perst",GPIOD_ASIS);
	x.intb=gpiod_get(&c->dev,"intb",GPIOD_ASIS);
	if (!desc_is(x.ready,x.r,10,false) || !desc_is(x.perst,x.r,1,true) ||
	    !desc_is(x.intb,x.t,41,false)) {
		if (!IS_ERR_OR_NULL(x.ready) && !desc_is(x.ready,x.r,10,false)) {
			powered=true;gpiod_put(x.ready);x.ready=NULL;
		}
		if (!IS_ERR_OR_NULL(x.perst) && !desc_is(x.perst,x.r,1,true)) {
			powered=true;gpiod_put(x.perst);x.perst=NULL;
		}
		if (!IS_ERR_OR_NULL(x.intb) && !desc_is(x.intb,x.t,41,false)) {
			powered=true;gpiod_put(x.intb);x.intb=NULL;
		}
		powered|=!pon_is_cold_any(&x);
		ret=-EBUSY; goto out;
	}
	stage="cold-after-claims";
	snapshot_all(&x,&check);
	if (!snapshot_same(obs,&check)) {powered=true;ret=-EPROTO;goto out;}
	/* Claim all pins first. PON preparation only drives LOW, native
	 * latch-before-OE; PERST stays asserted before opening any PON.
	 * Each flag set before call because a failed write can have changed
	 * the physical state. INTB always input; FW_PATCH never modified. */
	stage="pon-prepare-low";
	pon_prep=true;
	ret=flame_abc_pon_prepare(x.t,x.pon,&obs->pon);
	if (ret) goto out;
	stage="perst-prepare-low";
	perst_prep=true;
	ret=flame_abc_pmic_prepare(x.r,x.perst,1,&obs->perst);
	if (ret) goto out;
	stage="ready-prepare-input";
	ready_prep=true;
	ret=flame_abc_pmic_prepare(x.r,x.ready,10,&obs->ready);
	if (ret) goto out;
	stage="intb-prepare-input";
	intb_prep=true;
	ret=flame_abc_intb_prepare(x.t,x.intb,&obs->intb);
	if (ret) goto out;
	stage="cold-after-stock-preparation";
	ret=before(&x);
	if (ret) goto out;
''' + s[b:]
a=s.index('out:\n\t/* Last cold assertion')
b=s.index('\t/* On uncertain power-off retain claimed GPIO+module;',a)
s=s[:a]+'''out:
	/* After cold_once, powered indicates rollback ambiguity. On every
	 * preparation failure, first prove PON still LOW. Restore original
	 * PERST/READY/INTB while PON stays low; PON last. A failed final
	 * restore quarantines and suppresses every positive identity result. */
	if (!powered && (pon_prep || perst_prep || ready_prep || intb_prep)) {
		if (!pon_is_cold_any(&x)) rb=-EPROTO;
		if (!rb && intb_prep)
			rb=flame_abc_intb_restore(x.t,x.intb,&obs->intb);
		if (!rb && ready_prep)
			rb=flame_abc_pmic_restore(x.r,x.ready,10,&obs->ready);
		if (!rb && perst_prep)
			rb=flame_abc_pmic_restore(x.r,x.perst,1,&obs->perst);
		if (!rb && pon_prep)
			rb=flame_abc_pon_restore(x.t,x.pon,&obs->pon);
		if (!rb) {
			snapshot_all(&x,&check);
			if (!snapshot_same(obs,&check)) rb=-EPROTO;
		}
		if (rb) {
			powered=true;stage="original-state-restore-failed";ret=rb;
		} else if (ret>=0) stage="cold-restored";
	} else if (!powered && claims_started) {
		/* ASIS claim may have muxed/configured even on a failed call.
		 * Every exact pad must still equal the preclaim snapshot.
		 * Never treat PON-low alone as full claim rollback proof. */
		snapshot_all(&x,&check);
		if (!snapshot_same(obs,&check)) {
			powered=true;stage="claim-original-state-lost";ret=-EPROTO;
		}
	}
	if (pm) pm_runtime_put_autosuspend(ctrl);
	if (bus) i2c_unlock_bus(c->adapter,I2C_LOCK_SEGMENT);
	if (!powered) {
		if(!IS_ERR_OR_NULL(x.intb)) gpiod_put(x.intb);
		if(!IS_ERR_OR_NULL(x.perst)) gpiod_put(x.perst);
		if(!IS_ERR_OR_NULL(x.ready)) gpiod_put(x.ready);
		if(!IS_ERR_OR_NULL(x.pon)) gpiod_put(x.pon);
		if(module) module_put(x.geni_owner);
	}
''' + s[b:]
s=once(s,'result=perform(to_i2c_client(dev),false);','result=perform(to_i2c_client(dev),false,NULL);')
s=once(s,'ret=perform(to_i2c_client(dev),true);','ret=perform(to_i2c_client(dev),true,NULL);')
# Read all fields in a separate bounded, passive attribute under exact same lease.
s=once(s,'static DEVICE_ATTR_ADMIN_RO(preflight);','''static ssize_t pin_state_show(struct device *dev,struct device_attribute *a,char *buf)
{
	struct prep_snapshot o;
	const char *saved;
	ssize_t n;
	int ret;
	if (!uid_eq(current_euid(),GLOBAL_ROOT_UID) || !capable(CAP_SYS_ADMIN))
		return -EPERM;
	if (!mutex_trylock(&result_lock)) return -EBUSY;
	ret=flame_abc_lease_enter();
	if (ret) {mutex_unlock(&result_lock);return ret;}
	if (atomic_read(&spent)) {
		flame_abc_lease_exit(fault);mutex_unlock(&result_lock);return -EALREADY;
	}
	saved=stage;
	ret=perform(to_i2c_client(dev),true,&o);
	n=sysfs_emit(buf,"preflight %d stage=%s\\n",ret,stage);
#define EMIT_TLMM(name) do { \\
	n+=sysfs_emit_at(buf,n,#name " rc=%d mux=%u oe=%u pull=%u drive=%u latch=%u sample=%u\\n", \\
	o.name##_rc,o.name.mux,o.name.oe,o.name.pull,o.name.drive,o.name.latch,o.name.sample); \\
} while(0)
#define EMIT_PMIC(name) do { \\
	n+=sysfs_emit_at(buf,n,#name " rc=%d type=%u subtype=%u mode=%u vin=%u pull=%u dtest=%u source=%u drive=%u enable=%u status=%u\\n", \\
	o.name##_rc,o.name.type,o.name.kind,o.name.mode,o.name.vin,o.name.pull,o.name.dtest, \\
	o.name.src,o.name.drive,o.name.enabled,o.name.status); \\
} while(0)
	EMIT_TLMM(pon); EMIT_TLMM(intb);
	EMIT_PMIC(perst); EMIT_PMIC(ready); EMIT_PMIC(fw);
#undef EMIT_TLMM
#undef EMIT_PMIC
	stage=saved;
	flame_abc_lease_exit(fault);
	mutex_unlock(&result_lock);
	return n;
}
static DEVICE_ATTR_ADMIN_RO(pin_state);
static DEVICE_ATTR_ADMIN_RO(preflight);''')
s=once(s,'&dev_attr_preflight.attr,&dev_attr_identify.attr','&dev_attr_pin_state.attr,&dev_attr_preflight.attr,&dev_attr_identify.attr')
# Preserve the native stock INTB input proof before all power operations.
s=once(s,'static int before(void *ctx)', """static int intb_stock(struct cold *x)
{
	struct flame_abc_pon_state s;
	int ret=flame_abc_intb_snapshot(x->t,&s);
	return ret?ret:abc_intb_admissible(&s)||s.pull!=3||s.drive?-EPROTO:0;
}
static int before(void *ctx)""")
s=once(s,'ret=ready_sample(x);\n\treturn ret<0?ret:ret?-EBUSY:0;', 'ret=intb_stock(x); if (ret) return ret;\n\tret=ready_sample(x);\n\treturn ret<0?ret:ret?-EBUSY:0;')
s=once(s,'if(v!=on) return -EIO;\n\treturn flame_abc_pon_is(x->t,on);','if(v!=on) return -EIO;\n\tret=intb_stock(x);if (ret) return ret;\n\treturn flame_abc_pon_is(x->t,on);')
# Final late-admission transform uses static disabled DT owner. No I2C child,
# GPIO link or PIO-only mode exists until explicit identify.
s=once(s,'#include <linux/module.h>','#include <linux/module.h>\n#include <linux/kobject.h>\n#include <linux/sysfs.h>')
s=once(s,'static atomic_t spent=ATOMIC_INIT(0);','static atomic_t spent=ATOMIC_INIT(0);\nstatic bool late_activating;')
s=once(s,'static bool late_activating;', """static bool late_activating;
static struct task_struct *id_xfer_task;
static struct i2c_adapter *id_xfer_adapter;
static struct i2c_msg *id_xfer_msgs;
bool flame_abc_id_xfer_allowed(struct i2c_adapter *a,struct i2c_msg *m,int n)
{
	return n==2 && smp_load_acquire(&id_xfer_task)==current &&
	       READ_ONCE(id_xfer_adapter)==a && READ_ONCE(id_xfer_msgs)==m;
}
EXPORT_SYMBOL_GPL(flame_abc_id_xfer_allowed);""")
s=once(s,'static int chipid(void *ctx)\n{\n\tstruct cold *x=ctx;\n\tunion i2c_smbus_data d={};\n\tint ret=__i2c_smbus_xfer(x->c->adapter,x->c->addr,0,I2C_SMBUS_READ,\n\t\t\t0x00,I2C_SMBUS_BYTE_DATA,&d);\n\treturn ret<0?ret:ret?-EIO:d.byte;\n}\n','static int chipid(void *ctx)\n{\n\tstruct cold *x=ctx;\n\tu8 cmd=0,value=0;\n\tstruct i2c_msg msgs[2]={\n\t\t{.addr=0x66,.flags=0,.len=1,.buf=&cmd},\n\t\t{.addr=0x66,.flags=I2C_M_RD,.len=1,.buf=&value},\n\t};\n\t/* OEM SMBus byte-data equivalent; exact two one-byte FIFO messages,\n\t * no general DMA-safe buffer/PEC/retry. Native GENI verifies shape\n\t * and FIFO/loaded-proto state again immediately before transfer. */\n\tint ret;\n\tWRITE_ONCE(id_xfer_adapter,x->c->adapter);\n\tWRITE_ONCE(id_xfer_msgs,msgs);\n\tsmp_store_release(&id_xfer_task,current);\n\tret=__i2c_transfer(x->c->adapter,msgs,ARRAY_SIZE(msgs));\n\tsmp_store_release(&id_xfer_task,NULL);\n\tWRITE_ONCE(id_xfer_msgs,NULL);\n\tWRITE_ONCE(id_xfer_adapter,NULL);\n\treturn ret<0?ret:ret==ARRAY_SIZE(msgs)?value:-EIO;\n}\n')
s=once(s,'static int perform(struct i2c_client *c,bool passive,struct prep_snapshot *obs)', 'static int perform(struct i2c_adapter *a,struct i2c_client *c,bool passive,struct prep_snapshot *obs,const struct prep_snapshot *expected)')
s=once(s,'struct device *ctrl=c->adapter->dev.parent,*wrapper=ctrl?ctrl->parent:NULL;', 'struct device *ctrl=a?a->dev.parent:NULL,*wrapper=ctrl?ctrl->parent:NULL;')
s=once(s,'\tif (!same(&c->dev,ID) || !same(&c->adapter->dev,SE) ||\n\t    !same(ctrl,SE) || !same(wrapper,QUP) || c->addr!=0x66 ||\n\t    c->flags || !disabled(PCIE,true) || !disabled(PCIEPHY,false) ||\n\t    !disabled(PROFILE,false) || !disabled("/soc@0/video-codec@aa00000",false)) return -ENODEV;\n\tstage="pio-transport";\n\tif (!of_property_read_bool(ctrl->of_node,"google,flame-abc-pio-only"))\n\t\treturn -EOPNOTSUPP;','\tif (!a || (!passive && !c) || (c && (!same(&c->dev,ID) ||\n\t    c->adapter!=a || c->addr!=0x66 || c->flags)) ||\n\t    !same(&a->dev,SE) || !same(ctrl,SE) || !same(wrapper,QUP) ||\n\t    !flame_abc_variant_enabled() || !disabled(PCIE,true) ||\n\t    !disabled(PCIEPHY,false) || !disabled(PROFILE,false) ||\n\t    !disabled("/soc@0/video-codec@aa00000",false)) return -ENODEV;\n\tstage="native-fifo-transport";\n\tif (!of_property_read_bool(ctrl->of_node,"google,flame-abc-late-id"))\n\t\treturn -EOPNOTSUPP;')
s=once(s,'locks[4]=x.r; locks[5]=x.t; locks[6]=&c->dev;','locks[4]=x.r; locks[5]=x.t; locks[6]=c?&c->dev:NULL;')
s=once(s,'for (; n<ARRAY_SIZE(locks);n++)','for (; n<(c?ARRAY_SIZE(locks):ARRAY_SIZE(locks)-1);n++)')
assert s.count('strcmp(c->adapter->name,"Geni-I2C Flame cold PIO")')==2
s=s.replace('strcmp(c->adapter->name,"Geni-I2C Flame cold PIO")','strcmp(a->name,"Geni-I2C Flame late FIFO")',1)
s=once(s,'!named(&c->dev,"flame_abc_cold_id")','(c && !named(&c->dev,"flame_abc_cold_id"))')
s=once(s,'if (c->adapter->retries ||\n\t    !i2c_check_functionality(c->adapter,I2C_FUNC_SMBUS_READ_BYTE_DATA) ||','if (a->retries ||\n\t    !i2c_check_functionality(a,I2C_FUNC_I2C) ||')
s=once(s,'i2c_trylock_bus(c->adapter,I2C_LOCK_SEGMENT)','i2c_trylock_bus(a,I2C_LOCK_SEGMENT)')
s=once(s,'i2c_unlock_bus(c->adapter,I2C_LOCK_SEGMENT)','i2c_unlock_bus(a,I2C_LOCK_SEGMENT)')
s=once(s,'snapshot_all(&x,obs);\n\tret=prep_admissible(obs);','snapshot_all(&x,obs);\n\tif (expected && !snapshot_same(expected,obs)) {\n\t\tpowered=true;stage="late-bind-original-state-lost";ret=-EPROTO;goto out;\n\t}\n\tret=prep_admissible(obs);')
# Replace all device attrs with global kernel-owned one-shot and passive attrs.
a=s.index('static ssize_t identify_store(');b=s.index('static int add_gpio_link(',a)
pin=s[s.index('static ssize_t pin_state_show(',a):s.index('static DEVICE_ATTR_ADMIN_RO(pin_state);',a)]
pin=once(pin,'struct device *dev,struct device_attribute *a','struct kobject *k,struct kobj_attribute *a')
pin=once(pin,'ret=perform(to_i2c_client(dev),true,&o);','ret=passive_snapshot(&o);')
s=s[:a]+(S/'late-gate.inc').read_text()+pin+s[b:]
s=once(s,'!same(&c->dev,ID) || c->addr!=0x66)','!same(&c->dev,ID) || c->addr!=0x66 ||\n\t    !READ_ONCE(late_activating) || !flame_abc_variant_enabled())')
s=once(s,'strcmp(c->adapter->name,"Geni-I2C Flame cold PIO")','strcmp(c->adapter->name,"Geni-I2C Flame late FIFO")')
s=once(s,'.driver={.name="flame_abc_cold_id",.of_match_table=of_ids,.dev_groups=cold_groups}', '.driver={.name="flame_abc_cold_id",.of_match_table=of_ids,\n\t\t.probe_type=PROBE_FORCE_SYNCHRONOUS}')
s=once(s,'builtin_i2c_driver(flame_cold_driver);',(S/'late-init.inc').read_text().rstrip())
mod(r,s)
# Disabled immutable static template + late-property must be present to
# register the pure guard; ordinary R15 dormant/stock DTs do not opt in.
r='drivers/i2c/flame-cold-id/lease.c';s=get(r)
s=once(s,'static bool variant(void)\n{\n\tstruct device_node *n=of_find_node_by_path(ID);\n\tbool ok=n && of_device_is_available(n) &&\n\t\tof_device_is_compatible(n,"google,flame-s2mpg01-cold-id");\n\tof_node_put(n);\n\treturn ok && of_machine_is_compatible("google,floral-sm8150");\n}','bool flame_abc_variant_enabled(void)\n{\n\tstruct device_node *n=of_find_node_by_path(ID);\n\tstruct device_node *se=of_find_node_by_path(SE);\n\tconst char *status;\n\tbool ok=n && se && n->parent==se &&\n\t\t!of_property_read_string(n,"status",&status) &&\n\t\t!strcmp(status,"disabled") && of_device_is_available(se) &&\n\t\tof_property_read_bool(se,"google,flame-abc-late-id") &&\n\t\tof_device_is_compatible(n,"google,flame-s2mpg01-cold-id");\n\tof_node_put(n);of_node_put(se);\n\treturn ok && of_machine_is_compatible("google,floral-sm8150");\n}')
s=s.replace('variant()','flame_abc_variant_enabled()')
s=once(s,'const char *const exact[]={"/","/soc@0",QUP,SPMI,PM,','const char *const exact[]={"/","/soc@0",QUP,SPMI,PM,\n\t\t"/soc@0/geniqup@ac0000",')
s=once(s,'const char *const trees[]={SE,GPIO,TLMM,QUP "/spi@c84000",QUP "/spi@c94000",','const char *const trees[]={SE,GPIO,TLMM,QUP "/spi@c84000",QUP "/spi@c94000",\n\t\t"/soc@0/geniqup@ac0000/spi@a84000",\n\t\t"/soc@0/geniqup@ac0000/serial@a84000",')
mod(r,s)
# Ordinary firmware, DMA, resource and probe behavior restored. Native
# controller marks only exact verified FIFO/firmware adapter capability.
r='drivers/i2c/busses/i2c-qcom-geni.c';s=get(r)
s=once(s,'bool no_dma;','bool no_dma;\n\tbool abc_late_marked,abc_late_id;')
s=once(s,'#include <linux/i2c.h>','#include <linux/i2c.h>\n#include <linux/flame-abc-lease.h>')
s=once(s,'\t\tif (of_property_read_bool(dev->of_node,"google,flame-abc-pio-only")) {\n\t\t\tret=-ENODEV;\n\t\t\tgoto err_resources;\n\t\t}\n','')
a=s.index('	/* Only the exact Airbrush SE18 experiment is PIO-only.')
b=s.index('	if (fifo_disable) {',a)
s=s[:a]+(S/'geni-probe.inc').read_text()+s[b:]
s=once(s,'\tgi2c->err = 0;\n\treinit_completion(&gi2c->done);\n\tret = pm_runtime_get_sync(gi2c->se.dev);','	bool abc_id=false;\n\tint i;\n\t'+(S/'geni-shape.inc').read_text().lstrip()+'\n\tgi2c->err = 0;\n\treinit_completion(&gi2c->done);\n\tret = pm_runtime_get_sync(gi2c->se.dev);')
# translate escape sequences added to Python source replacement literals by writing
# source fragments directly wherever possible.
s=once(s,'\tqcom_geni_i2c_conf(gi2c);\n\n\tif (gi2c->gpi_mode)','\t/* Never dispatch a late Airbrush ID into GPI or unknown firmware.\n\t * Both lengths are one byte: native FIFO selects no DMA below 32. */\n\tif (abc_id && (gi2c->gpi_mode || geni_se_read_proto(&gi2c->se)!=GENI_SE_I2C ||\n\t    (readl_relaxed(gi2c->se.base+GENI_IF_DISABLE_RO)&FIFO_IF_DISABLE))) {\n\t\tret=-EOPNOTSUPP;\n\t\tgoto abc_out;\n\t}\n\tqcom_geni_i2c_conf(gi2c);\n\n\tif (gi2c->gpi_mode)')
s=once(s,'\tpm_runtime_put_autosuspend(gi2c->se.dev);\n\tgi2c->cur = NULL;','abc_out:\n\tpm_runtime_put_autosuspend(gi2c->se.dev);\n\tgi2c->cur = NULL;')
mod(r,s)
# Patch generation after all changes, preimage pin includes exact bytes.
(root/'r16-prep.patch').write_text(''.join(''.join(difflib.unified_diff(old.splitlines(True),new.splitlines(True),fromfile='a/'+r if old else '/dev/null',tofile='b/'+r)) for r,(old,new) in records.items()))
(root/'BASE-SHA256SUMS').write_text(''.join(hashlib.sha256(old.encode()).hexdigest()+'  '+r+'\n' for r,(old,new) in records.items() if old))
