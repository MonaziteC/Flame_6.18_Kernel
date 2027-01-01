// SPDX-License-Identifier: GPL-2.0-only
/* Exact-device manual-unbind guard, compiled only for cold-ID build. */
#include <linux/device.h>
#include <linux/mutex.h>
#include <linux/of.h>
#include <linux/suspend.h>
#include <linux/init.h>
#include <linux/errno.h>
#include <linux/reboot.h>
#include <linux/kobject.h>
#include <linux/kernel.h>
#include "flame-abc-lease.h"

#define QUP "/soc@0/geniqup@cc0000"
#define SE QUP "/i2c@c84000"
#define ID SE "/s2mpg01-id@66"
#define SPMI "/soc@0/spmi@c440000"
#define PM SPMI "/pmic@4"
#define GPIO PM "/gpio@c000"
#define TLMM "/soc@0/pinctrl@3100000"
static DEFINE_MUTEX(guard);
static bool quarantined;
static bool notifier_ok;
static bool stopping;

static bool variant(void)
{
	struct device_node *n=of_find_node_by_path(ID);
	bool ok=n && of_device_is_available(n) &&
		of_device_is_compatible(n,"google,flame-s2mpg01-cold-id");
	of_node_put(n);
	return ok && of_machine_is_compatible("google,floral-sm8150");
}
/* Pure OF mutation veto for only fixed Airbrush DT nodes, **throughout**
 * the explicit experiment boot. Called before any actual mutation; OF
 * mutex serializes property/node changes, not the active transaction.
 * Exact ancestors only; separately list subtrees of involved providers.
 * Ordinary dynamic Venus children of /soc@0 remain mutable. */
static bool frozen_match(struct device_node *n,const char *path,bool subtree)
{
	struct device_node *target=of_find_node_by_path(path);
	bool hit=false;
	struct device_node *p=n;
	if (!target) return false;
	for (;;) {
		if (!p) break;
		if (p==target ||
		    (p->parent && p->parent==target->parent &&
		     p->full_name && target->full_name &&
		     !strcmp(kbasename(p->full_name),kbasename(target->full_name)))) {
			hit=true;break;
		}
		if (!subtree) break;
		p=p->parent;
	}
	of_node_put(target);
	return hit;
}
bool flame_abc_of_frozen(struct device_node *np)
{
	static const char *const exact[]={"/","/soc@0",QUP,SPMI,PM,
		"/soc@0/clock-controller@100000","/soc@0/dma-controller@c00000",
		"/soc@0/iommu@15000000","/soc@0/rsc@18200000",
		"/soc@0/rsc@18200000/clock-controller",
		"/soc@0/interrupt-controller@17a00000","/soc@0/interrupt-controller@b220000",
		"/clocks","/clocks/sleep-clk","/clocks/xo-board",
		"/psci","/psci/power-domain-cpu-cluster0"};
	static const char *const trees[]={SE,GPIO,TLMM,QUP "/spi@c84000",QUP "/spi@c94000",
		"/soc@0/pcie@1c08000","/soc@0/phy@1c0e000","/airbrush-profile"};
	int i;
	if (!variant()) return false;
	for(i=0;i<ARRAY_SIZE(exact);i++)
		if(frozen_match(np,exact[i],false)) return true;
	for(i=0;i<ARRAY_SIZE(trees);i++)
		if(frozen_match(np,trees[i],true)) return true;
	return false;
}
/* Only manual sysfs unbind for the explicit OF dependency allowlist is serialized. A
 * sysfs detach can hold its token across device_remove; the active client
 * therefore uses trylock, never waits on a detach holding this guard. */
int flame_abc_unbind_enter(struct device *dev)
{
	if (!dev || !dev->of_node || !flame_abc_of_frozen(dev->of_node)) return 0;
	if (!mutex_trylock(&guard)) return -EBUSY;
	if (quarantined) {
		mutex_unlock(&guard);
		return -EBUSY;
	}
	return 1;
}
void flame_abc_unbind_exit(int token)
{
	if (token==1) mutex_unlock(&guard);
}
int flame_abc_lease_enter(void)
{
	if (!notifier_ok || !variant() || system_state!=SYSTEM_RUNNING ||
	    IS_ENABLED(CONFIG_OF_OVERLAY) || IS_ENABLED(CONFIG_MODULE_FORCE_UNLOAD))
		return -EOPNOTSUPP;
	if (!mutex_trylock(&system_transition_mutex)) return -EBUSY;
	if (!mutex_trylock(&guard)) {
		mutex_unlock(&system_transition_mutex);
		return -EBUSY;
	}
	if (quarantined || stopping || system_state!=SYSTEM_RUNNING) {
		mutex_unlock(&guard);
		mutex_unlock(&system_transition_mutex);
		return -EBUSY;
	}
	return 0;
}
void flame_abc_lease_exit(bool quarantine)
{
	if (quarantine) WRITE_ONCE(quarantined,true);
	mutex_unlock(&guard);
	mutex_unlock(&system_transition_mutex);
}
static int flame_pm(struct notifier_block *nb,unsigned long action,void *p)
{
	if (READ_ONCE(quarantined) &&
	    (action==PM_SUSPEND_PREPARE || action==PM_HIBERNATION_PREPARE ||
	     action==PM_RESTORE_PREPARE))
		return NOTIFY_BAD;
	return NOTIFY_DONE;
}
static struct notifier_block pm_nb={.notifier_call=flame_pm};
static int stop(struct notifier_block *nb,unsigned long action,void *p)
{
	/* Internal kernel_restart() need not hold system_transition_mutex;
	 * orderly device_shutdown must wait for our finite active owner,
	 * and no new operation may start afterwards. Panic/emergency reset
	 * bypass notifiers and remain unqualified. */
	mutex_lock(&guard);
	stopping=true;
	mutex_unlock(&guard);
	return NOTIFY_DONE;
}
static struct notifier_block reboot_nb={.notifier_call=stop,.priority=INT_MAX};
static int __init guard_init(void)
{
	if (!variant() || register_pm_notifier(&pm_nb)) return 0;
	if (register_reboot_notifier(&reboot_nb)) {
		unregister_pm_notifier(&pm_nb);
		return 0;
	}
	notifier_ok=true;
	return 0;
}
subsys_initcall(guard_init);
