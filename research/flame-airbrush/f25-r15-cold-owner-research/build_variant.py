#!/usr/bin/env python3
"""Generate a future cold-owner source patch and isolated modified object inputs.
Does not operate a device, commit or modify supplied ACK or ext input."""
from pathlib import Path
import argparse,difflib,hashlib,re,shlex,subprocess,os
P=Path(__file__).resolve().parent; S=P/'src'
p=argparse.ArgumentParser();p.add_argument('--ack',required=True,type=Path);p.add_argument('--out',required=True,type=Path);p.add_argument('--geni-cmd',required=True,type=Path,help='Exact previous external GENI .o.cmd');a=p.parse_args()
L=a.ack; o=a.out
def once(s,x,y):
    assert s.count(x)==1, x
    return s.replace(x,y)
def get(rel):return (L/rel).read_text()
def put(rel,s):
    x=P/'modified'/rel;x.parent.mkdir(parents=True,exist_ok=True);x.write_text(s)
records={}
def mod(rel,s):
    orig=get(rel);records[rel]=(orig,s);put(rel,s)
r='drivers/base/bus.c';s=get(r);s=once(s,'#include "base.h"','#include "base.h"\n#include <linux/flame-abc-lease.h>')
s=once(s,'\t\tdevice_driver_detach(dev);\n\t\terr = count;', '''		int token = flame_abc_unbind_enter(dev);
		if (token < 0)
			err = token;
		else {
			device_driver_detach(dev);
			flame_abc_unbind_exit(token);
			err = count;
		}''')
s += '''
#ifdef CONFIG_FLAME_ABC_COLD_ID
/* Verify **actual** managed link closure, not merely the static DT estimate.
 * The caller holds the exact-device unbind lease. A non-static supplier,
 * unknown path, or graph too large to audit on the stack fails closed.
 */
#define ABC_MAX_GRAPH 128
static bool abc_graph_visit(struct device *d,struct device **seen,unsigned int *used,unsigned int depth)
{
	struct device_link *l;
	unsigned int i;
	if (!d) return true;
	for(i=0;i<*used;i++) if(seen[i]==d) return true;
	if (*used>=ABC_MAX_GRAPH || depth>=16) return false;
	seen[(*used)++]=d;
	if (d->of_node && !flame_abc_of_frozen(d->of_node)) return false;
	if (d->driver && (!d->of_node ||
	    (d->driver->owner && strcmp(d->driver->name,"geni_i2c")))) return false;
	if (!abc_graph_visit(d->parent,seen,used,depth+1)) return false;
	dev_for_each_link_to_supplier(l,d) {
		if (!(l->flags&DL_FLAG_MANAGED) || (l->flags&DL_FLAG_SYNC_STATE_ONLY))
			continue;
		if (READ_ONCE(l->status)!=DL_STATE_ACTIVE ||
		    !abc_graph_visit(l->supplier,seen,used,depth+1)) return false;
	}
	return true;
}
int flame_abc_supplier_graph_check(struct device **devices,unsigned int n)
{
	struct device *seen[ABC_MAX_GRAPH];
	unsigned int used=0,i;
	int idx=device_links_read_lock(), ret=0;
	for(i=0;i<n;i++) if(!abc_graph_visit(devices[i],seen,&used,0)){ret=-EXDEV;break;}
	device_links_read_unlock(idx);
	return ret;
}
#endif
'''
mod(r,s)
r='drivers/pinctrl/qcom/pinctrl-msm.c';s=get(r)
s=once(s,'#include "pinctrl-msm.h"','#include "pinctrl-msm.h"\n#include <linux/flame-abc-lease.h>')
mod(r,s+'\n'+(S/'msm-reader.inc').read_text())
r='drivers/i2c/busses/i2c-qcom-geni.c';s=get(r)
s=once(s,'\tif (proto == GENI_SE_INVALID_PROTO) {','\tif (proto == GENI_SE_INVALID_PROTO) {\n\t\tif (of_property_read_bool(dev->of_node,"google,flame-abc-pio-only")) {\n\t\t\tret=-ENODEV;\n\t\t\tgoto err_resources;\n\t\t}')
s=once(s,'\tif (fifo_disable) {','''	/* Only the exact Airbrush SE18 experiment is PIO-only. Existing
	 * GENI controllers and clients are unchanged. Old external GENI
	 * modules lack the strict adapter-name token and cannot be used. */
	if (of_property_read_bool(dev->of_node,"google,flame-abc-pio-only")) {
		struct device_node *n = of_find_node_by_path("/soc@0/geniqup@cc0000/i2c@c84000");
		bool ok = n && n==dev->of_node &&
			of_machine_is_compatible("google,floral-sm8150");
		of_node_put(n);
		if (!ok || fifo_disable) {
			ret=-EOPNOTSUPP;
			goto err_resources;
		}
		gi2c->no_dma=true;
		strscpy(gi2c->adap.name,"Geni-I2C Flame cold PIO",sizeof(gi2c->adap.name));
	}
	if (fifo_disable) {''')
mod(r,s)
# OF APIs must reject before mutation and before notifier callbacks. On
# changesets both forward and rollback public paths enter entire-entry
# preflight under the actual of_mutex, never abort halfway due to an
# Airbrush frozen-node hit.
r='drivers/of/base.c';s=get(r)
s=re.sub(r'(?m)^(#include [^\n]+)$',r'\1\n#include <linux/flame-abc-lease.h>',s,count=1)
for call in ['rc = __of_add_property(np, prop);','rc = __of_remove_property(np, prop);','rc = __of_update_property(np, newprop, &oldprop);']:
    s=once(s,'\tmutex_lock(&of_mutex);\n\t'+call,
           '\tmutex_lock(&of_mutex);\n\tif (flame_abc_of_frozen(np)) rc=-EBUSY;\n\telse '+call)
mod(r,s)
r='drivers/of/dynamic.c';s=get(r)
s=re.sub(r'(?m)^(#include [^\n]+)$',r'\1\n#include <linux/flame-abc-lease.h>',s,count=1)
for call in ['__of_attach_node(np);','__of_detach_node(np);']:
    s=once(s,'\tmutex_lock(&of_mutex);\n\t'+call,
           '\tmutex_lock(&of_mutex);\n\tif (flame_abc_of_frozen(np)) {\n'
           '\t\tmutex_unlock(&of_mutex);\n\t\treturn -EBUSY;\n\t}\n\t'+call)
for tag in ['applying','reverting']:
    s=once(s,'\tpr_debug("changeset: '+tag+'...\\n");',
           '\t/* Preflight all entries before any side effect, including rollback. */\n'
           '\tlist_for_each_entry(ce, &ocs->entries, node)\n'
           '\t\tif (flame_abc_of_frozen(ce->np)) return -EBUSY;\n'
           '\tpr_debug("changeset: '+tag+'...\\n");')
mod(r,s)
r='drivers/i2c/Kconfig';s=get(r)
s=s+'''
config FLAME_ABC_COLD_ID
    bool "Floral manually-triggered cold PMIC ID experiment"
    depends on ARM64 && I2C=y && OF && !OF_OVERLAY && PM_SLEEP
    depends on GPIOLIB && PINCTRL_SM8150=y && PINCTRL_QCOM_SPMI_PMIC=y
    depends on SPMI_MSM_PMIC_ARB=y && MFD_SPMI_PMIC=y && QCOM_GENI_SE=y
    depends on !MODULE_FORCE_UNLOAD && !I2C_CHARDEV && !I2C_SLAVE && !GPIO_SYSFS
    depends on SM_GCC_8150=y && QCOM_GPI_DMA=y && QCOM_CLK_RPMH=y && ARM_SMMU=y
    default n
    help
      Experimental manual diagnostic only. Requires exact separate DT and
      lifetime/physical qualification. Never enable in normal production.
'''
mod(r,s)
r='drivers/i2c/Makefile';mod(r,get(r)+'\nobj-$(CONFIG_FLAME_ABC_COLD_ID) += flame-cold-id/\n')
for n in ['cold-id.c','lease.c','cold-seq.h','Kbuild']:
    r='drivers/i2c/flame-cold-id/'+n
    s=(S/n).read_text().replace('#include "flame-abc-lease.h"','#include <linux/flame-abc-lease.h>')
    records[r]=('',s);put(r,s)
r='include/linux/flame-abc-lease.h';s=(S/'flame-abc-lease.h').read_text();records[r]=('',s);put(r,s)
patch=''.join(''.join(difflib.unified_diff(old.splitlines(True),new.splitlines(True),fromfile=('a/'+r if old else '/dev/null'),tofile='b/'+r)) for r,(old,new) in records.items())
(P/'cold-owner.patch').write_text(patch)
(P/'BASE-SHA256SUMS').write_text(''.join(hashlib.sha256(old.encode()).hexdigest()+'  '+r+'\n' for r,(old,new) in records.items() if old))
# Independently reuse exact actual ACK command lines for changed existing
# objects, adding local include dir. Source and output both point into
# isolated directory, not original source/build tree.
for r in ['drivers/base/bus.c','drivers/pinctrl/qcom/pinctrl-msm.c','drivers/i2c/busses/i2c-qcom-geni.c','drivers/of/base.c','drivers/of/dynamic.c']:
    rp=Path(r);stem=rp.stem
    cmdfile=o/rp.parent/('.'+stem+'.o.cmd')
    if not cmdfile.exists():
        assert stem=='i2c-qcom-geni'
        cmdfile=a.geni_cmd
    line=cmdfile.read_text().splitlines()[0].split(' := ',1)[1].split(' ; ',1)[0]
    args=shlex.split(line);srcidx=next(i for i,v in enumerate(args) if v.endswith('/'+stem+'.c') or v==stem+'.c')
    src=args[srcidx];assert src.endswith(stem+'.c'),src
    args[srcidx]=str(P/'modified'/r)
    outidx=args.index('-o')+1
    dest=P/'modified'/rp.parent/(stem+'.o');args[outidx]=str(dest)
    for i,v in enumerate(args):
        if v.startswith('-Wp,-MMD,'): args[i]='-Wp,-MMD,'+str(dest)+'.d'
    args.extend(['-I'+str(P/'modified/include'),'-I'+str(L/rp.parent),'-DCONFIG_FLAME_ABC_COLD_ID=1'])
    # Existing source has relative ../ private headers, include original
    # source dir as second search path; actual unmodified headers remain.
    print('compile isolated',r,flush=True)
    cwd=cmdfile.parent if stem=='i2c-qcom-geni' else o
    subprocess.run(args,cwd=cwd,check=True)
