from pathlib import Path
import subprocess,tempfile,sys
assert len(sys.argv)==2
source=(Path(sys.argv[1])/'drivers/usb/dwc3/dwc3-qcom-legacy.c').read_text()
start=source.index('#define FLAME_VBUS_PROPERTY'); stop=source.index('#else\nstatic inline void dwc3_qcom_flame_vbus_start',start)
actual=source[start:stop]
fixture=r'''
#include <assert.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <errno.h>
#include <stdlib.h>
typedef uint32_t u32;
#define UTMI_OTG_VBUS_VALID (1u<<20)
#define SW_SESSVLD_SEL (1u<<28)
#define QSCRATCH_HS_PHY_CTRL 0
#define POWER_SUPPLY_TYPE_USB 1
#define POWER_SUPPLY_PROP_PRESENT 2
#define PSY_EVENT_PROP_CHANGED 3
#define DL_FLAG_AUTOREMOVE_CONSUMER 4
#define USB_DR_MODE_PERIPHERAL 2
#define USB_SPEED_HIGH 3
#define NOTIFY_DONE 0
#define READ_ONCE(x) (x)
#define WRITE_ONCE(x,v) ((x)=(v))
#define IS_ERR_OR_NULL(x) (!(x))
#define container_of(ptr,type,member) ((type *)((char *)(ptr)-offsetof(type,member)))
#define dev_info(...) ((void)0)
#define dev_warn(...) ((void)0)
#define msecs_to_jiffies(x) (x)
struct device_node {int ok;};
struct device { struct device_node *of_node; bool bound, lock_ok;};
struct platform_device { struct device dev; void*drvdata;};
struct usb_gadget {void *udc; int refs;};
struct power_supply_desc {int type;};
struct power_supply {struct { struct device *parent; } dev; struct power_supply_desc *desc;};
union power_supply_propval {int intval;};
struct work_struct {int unused;};
struct delayed_work {struct work_struct work; void (*fn)(struct work_struct*);};
struct notifier_block {int(*notifier_call)(struct notifier_block*,unsigned long,void*);};
struct dwc3 {int dr_mode; struct usb_gadget *gadget;};
struct dwc3_qcom {struct device *dev;u32 *qscratch_base;struct platform_device *dwc3;int mode;struct power_supply *flame_vbus_psy;struct notifier_block flame_vbus_nb;struct delayed_work flame_vbus_work;struct usb_gadget *flame_vbus_gadget;bool flame_vbus_started,flame_vbus_valid,flame_vbus_present,flame_vbus_refresh;};
static const int system_freezable_wq=1;
static struct device_node node={1};static struct platform_device pd, child;
static struct device glue;static struct usb_gadget g1,g2;
static struct dwc3 dwc;static struct power_supply_desc desc;static struct power_supply psy;static struct dwc3_qcom q;
static bool available, exact_node, property, extcon, link_ok;
static int get_ret, val_present,pm_ret, notifier_ret,max_speed;
static int puts,links,provider_puts,reg_reads,mmio_writes,udc_calls,last_udc,queue_calls,mod_calls,notify_reg,notify_unreg,work_disabled,pm_refs,phase,read_calls;
static u32 hs;
static void zero(void){
 node.ok=1;pd.dev=(struct device){&node,true,true};child.dev=(struct device){&node,true,true};glue=(struct device){&node,true,true};
 g1=(struct usb_gadget){(void*)1,0};g2=(struct usb_gadget){(void*)1,0};dwc=(struct dwc3){USB_DR_MODE_PERIPHERAL,&g1};child.drvdata=&dwc;
 desc.type=POWER_SUPPLY_TYPE_USB;psy=(struct power_supply){{&pd.dev},&desc};hs=0x8badbeef|UTMI_OTG_VBUS_VALID|SW_SESSVLD_SEL;
 q=(struct dwc3_qcom){.dev=&glue,.qscratch_base=&hs,.dwc3=&child,.mode=USB_DR_MODE_PERIPHERAL};
 available=true;exact_node=true;property=true;extcon=false;link_ok=true;get_ret=0;val_present=1;pm_ret=0;notifier_ret=0;max_speed=USB_SPEED_HIGH;
 puts=links=provider_puts=reg_reads=mmio_writes=udc_calls=last_udc=queue_calls=mod_calls=notify_reg=notify_unreg=work_disabled=pm_refs=phase=read_calls=0;
}
static struct device_node *of_parse_phandle(struct device_node *x,const char*s,int idx){assert(!strcmp(s,"google,flame-vbus-status"));return property?&node:NULL;}
static struct platform_device *of_find_device_by_node(struct device_node*x){return available?&pd:NULL;}
static void of_node_put(struct device_node*x){}
static int device_trylock(struct device*d){return d->lock_ok;}
static bool device_is_bound(struct device*d){return d->bound;}
static void device_unlock(struct device*d){}
static void put_device(struct device*d){assert(d==&pd.dev);provider_puts++;}
static struct device_node *dev_fwnode(struct device*d){return d->of_node;}
static struct power_supply *power_supply_get_by_reference(struct device_node *n,const char*s){assert(!strcmp(s,"google,flame-vbus-status"));return available?&psy:NULL;}
static void power_supply_put(struct power_supply*p){assert(p==&psy);puts++;if(q.flame_vbus_started && work_disabled)assert(phase==2);}
static void *device_link_add(struct device*a,struct device*b,int flag){assert(a==&glue&&b==&pd.dev&&flag==DL_FLAG_AUTOREMOVE_CONSUMER);links++;return link_ok?&q:NULL;}
static int power_supply_get_property(struct power_supply*p,int prop,union power_supply_propval*v){assert(p==&psy&&prop==POWER_SUPPLY_PROP_PRESENT);read_calls++;if(get_ret)return get_ret;v->intval=val_present;return 0;}
static void *platform_get_drvdata(struct platform_device*p){return p->drvdata;}
static int pm_runtime_resume_and_get(struct device*d){assert(d==&glue);if(pm_ret<0)return pm_ret;pm_refs++;return 0;}
static void pm_runtime_mark_last_busy(struct device*d){assert(pm_refs==1);}
static void pm_runtime_put_autosuspend(struct device*d){assert(pm_refs==1);pm_refs--;}
static u32 readl(u32 *p){assert(pm_refs==1);reg_reads++;return *p;}
static void writel(u32 v,u32*p){assert(pm_refs==1);mmio_writes++;*p=v;}
static void usb_udc_vbus_handler(struct usb_gadget*g,bool value){assert(g==dwc.gadget&&g->udc);assert(pm_refs==1);assert(!!(hs&UTMI_OTG_VBUS_VALID)==value);udc_calls++;last_udc=value;}
static struct usb_gadget *usb_get_gadget(struct usb_gadget*g){g->refs++;return g;}
static void usb_put_gadget(struct usb_gadget*g){assert(g->refs==1);g->refs--;if(q.flame_vbus_started&&work_disabled)assert(phase==2);}
static struct delayed_work *to_delayed_work(struct work_struct*w){return container_of(w,struct delayed_work,work);}
static void queue_delayed_work(int wq,struct delayed_work*w,int delay){assert(wq==system_freezable_wq&&(!delay||delay==1000)&&w==&q.flame_vbus_work);queue_calls++;}
static void mod_delayed_work(int wq,struct delayed_work*w,int delay){assert(wq==system_freezable_wq&&delay==0);mod_calls++;}
static bool of_property_present(struct device_node*n,const char*s){return !strcmp(s,"extcon")?extcon:property;}
static bool of_machine_is_compatible(const char*s){return exact_node;}
static bool of_device_is_compatible(struct device_node*n,const char*s){return exact_node;}
static bool of_device_is_available(struct device_node*n){return n->ok;}
static int usb_get_maximum_speed(struct device*d){return max_speed;}
#define INIT_DEFERRABLE_WORK(w,f) ((w)->fn=(f))
static int power_supply_reg_notifier(struct notifier_block*b){notify_reg++;return notifier_ret;}
static void power_supply_unreg_notifier(struct notifier_block*b){notify_unreg++;assert(!phase);phase=1;}
static void disable_delayed_work_sync(struct delayed_work*w){assert(phase==1);phase=2;work_disabled++;}
'''
main=r'''
static void tick(void){dwc3_qcom_flame_vbus_work(&q.flame_vbus_work.work);assert(pm_refs==0);}
static void start(void){dwc3_qcom_flame_vbus_start(&q);assert(q.flame_vbus_started&&notify_reg==1);}
int main(void){
 int checks=0;
 for(unsigned i=0;i<65536;i++)for(int p=0;p<2;p++){
  uint32_t v=(i<<16)|(i^0x9876),out=dwc3_qcom_flame_hs_session(v,p);assert((out&~(UTMI_OTG_VBUS_VALID|SW_SESSVLD_SEL))==(v&~(UTMI_OTG_VBUS_VALID|SW_SESSVLD_SEL)));assert(out&SW_SESSVLD_SEL);assert(!!(out&UTMI_OTG_VBUS_VALID)==p);checks++;
 }
 for(int valid=0;valid<2;valid++)for(int old=0;old<2;old++)for(int new=0;new<2;new++)for(int p=0;p<2;p++){
  assert(dwc3_qcom_flame_report(valid,old,new,p)==((new||!valid)?!p:old!=p));checks++;
 }
 zero();start();tick();assert(q.flame_vbus_valid&&q.flame_vbus_present&&mmio_writes==1&&udc_calls==0&&g1.refs==1&&links==1);checks++;
 tick();assert(mmio_writes==1&&udc_calls==0);checks++;
 val_present=0;tick();assert(!q.flame_vbus_present&&udc_calls==1&&!last_udc&&!(hs&UTMI_OTG_VBUS_VALID));checks++;
 tick();assert(udc_calls==1&&mmio_writes==2);checks++;
 get_ret=-EIO;val_present=1;tick();assert(!q.flame_vbus_present&&udc_calls==1&&mmio_writes==2);checks++;
 get_ret=0;val_present=2;tick();assert(!q.flame_vbus_present&&udc_calls==1);checks++;
 val_present=1;pm_ret=-EIO;tick();assert(!q.flame_vbus_present&&udc_calls==1&&mmio_writes==2);checks++;
 pm_ret=0;tick();assert(q.flame_vbus_present&&udc_calls==2&&last_udc&&hs&UTMI_OTG_VBUS_VALID);checks++;
 dwc3_qcom_flame_vbus_notify(&q.flame_vbus_nb,PSY_EVENT_PROP_CHANGED,&q);assert(mod_calls==0);checks++;
 dwc3_qcom_flame_vbus_notify(&q.flame_vbus_nb,999,&psy);assert(mod_calls==0);checks++;
 dwc3_qcom_flame_vbus_notify(&q.flame_vbus_nb,PSY_EVENT_PROP_CHANGED,&psy);assert(mod_calls==1);checks++;
 dwc3_qcom_flame_vbus_resume(&q);assert(q.flame_vbus_refresh&&mod_calls==2);tick();assert(!q.flame_vbus_refresh&&mmio_writes==4&&udc_calls==2);checks++;
 child.dev.bound=false;val_present=0;tick();assert(udc_calls==2&&mmio_writes==4);checks++;
 child.dev.bound=true;dwc.gadget=&g2;tick();assert(g1.refs==0&&g2.refs==1&&!q.flame_vbus_present&&udc_calls==3);checks++;
 child.dev.lock_ok=false;val_present=1;tick();assert(udc_calls==3&&!q.flame_vbus_present);checks++;
 child.dev.lock_ok=true;tick();assert(udc_calls==4&&q.flame_vbus_present);checks++;
 dwc3_qcom_flame_vbus_stop(&q);assert(notify_unreg==1&&work_disabled==1&&puts==1&&g2.refs==0);checks++;
 zero();start();val_present=0;tick();assert(udc_calls==1&&!last_udc&&q.flame_vbus_valid);checks++;
 zero();start();available=false;tick();assert(!q.flame_vbus_psy&&!mmio_writes&&!udc_calls);available=true;tick();assert(q.flame_vbus_psy&&q.flame_vbus_valid&&udc_calls==0);checks++;
 zero();start();pd.dev.bound=false;tick();assert(!q.flame_vbus_psy&&!links&&!mmio_writes);checks++;
 zero();start();link_ok=false;tick();assert(!q.flame_vbus_psy&&puts==1&&!mmio_writes);checks++;
 zero();start();desc.type=999;tick();assert(!q.flame_vbus_psy&&puts==1&&!links&&!mmio_writes);checks++;
 zero();extcon=true;dwc3_qcom_flame_vbus_start(&q);assert(!q.flame_vbus_started&&!notify_reg);checks++;
 zero();exact_node=false;dwc3_qcom_flame_vbus_start(&q);assert(!q.flame_vbus_started&&!notify_reg);checks++;
 zero();max_speed=999;dwc3_qcom_flame_vbus_start(&q);assert(!q.flame_vbus_started&&!notify_reg);checks++;
 zero();property=false;dwc3_qcom_flame_vbus_start(&q);assert(!q.flame_vbus_started&&!notify_reg);checks++;
 zero();notifier_ret=-EIO;dwc3_qcom_flame_vbus_start(&q);assert(!q.flame_vbus_started&&notify_reg==1&&!queue_calls);checks++;
 printf("actual production helpers, worker, notifier, start/stop/resume and supplier mocks: %d PASS\n",checks);return 0;
}
'''
# Rename fixture variable puts to avoid stdio puts symbol collision.
fixture=fixture.replace('puts,links','psy_puts,links').replace('puts=links','psy_puts=links').replace(';puts++;',';psy_puts++;')
main=main.replace('puts==','psy_puts==')
with tempfile.TemporaryDirectory(prefix='flame-usb-test-') as td:
    p=Path(td)
    (p/'production-test.c').write_text(fixture+actual+main)
    subprocess.run(['cc','-std=c11','-Wall','-Wextra','-Werror','-Wno-unused-parameter','-o',str(p/'production-test'),str(p/'production-test.c')],check=True)
    subprocess.run([str(p/'production-test')],check=True)
