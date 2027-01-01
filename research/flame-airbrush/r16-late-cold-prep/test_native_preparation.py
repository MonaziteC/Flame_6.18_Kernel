#!/usr/bin/env python3
"""Host fault-injection using exact compiled source bodies, no device IO.
Tests true native preparation planners/rollback decisions and one-shot token.
Does not emulate electrical physics, locking concurrency or hardware.
"""
from pathlib import Path
import re,subprocess,tempfile,os
P=Path(__file__).resolve().parent
M=P/'modified'
def extract(s,name):
 m=re.search(r'(?m)^(?:static )?(?:inline )?[^\n;{}]*\b'+re.escape(name)+r'\s*\(',s)
 assert m,name
 a=s.index('{',m.end());d=1;i=a+1
 while d:
  d+=(s[i]=='{')-(s[i]=='}');i+=1
 return s[m.start():i]+'\n'
h=(M/'include/linux/flame-abc-lease.h').read_text()
types='\n'.join(re.search(r'struct '+n+r'\s*\{[^}]+\};',h,re.S).group(0) for n in ('flame_abc_pon_state','flame_abc_pmic_state'))
base='''
#include <stdbool.h>
#include <stdint.h>
#include <string.h>
#include <stdio.h>
#include <assert.h>
#include <errno.h>
typedef uint8_t u8;
'''
planner=(M/'include/linux/flame-abc-cold-prep.h').read_text()
pmic=(M/'drivers/pinctrl/qcom/pinctrl-spmi-gpio.c').read_text()
pon=(M/'drivers/pinctrl/qcom/pinctrl-msm.c').read_text()
cold=(M/'drivers/i2c/flame-cold-id/cold-id.c').read_text()
# Actual PMIC change body, including all register order, field admission and cache sync branch.
pmic_mock=r'''
struct device { int id; };
struct gpio_desc { int id; };
struct pinctrl_dev { int mutex; };
struct pmic_gpio_state { struct pinctrl_dev *ctrl; };
static struct pinctrl_dev ctr;static struct pmic_gpio_state pr={&ctr};
static struct device dev; static struct gpio_desc gd;
static struct flame_abc_pmic_state pm;
static int writes,fail_at,apply_failed,drift_after,cache_updates,locked,claim_ok=1;
static unsigned int logoff[16],logval[16];
static struct pmic_gpio_state *abc_pmic_provider(struct device *d){return d==&dev?&pr:0;}
static bool mutex_trylock(int *p){ if(locked)return false;locked=1;return true;}
static void mutex_unlock(int *p){assert(locked);locked=0;}
static bool abc_pmic_claimed(struct pmic_gpio_state*s,struct gpio_desc*d,unsigned int pin){return d==&gd && claim_ok;}
static int abc_pmic_read_fields(struct pmic_gpio_state*s,unsigned int pin,struct flame_abc_pmic_state*r){assert(locked);*r=pm;return 0;}
static int abc_pmic_write_field(struct pmic_gpio_state*s,unsigned int pin,u8 off,u8 mask,u8 val){
 assert(locked && writes<16);logoff[writes]=off;logval[writes]=val;writes++;
 if(writes==fail_at&&!apply_failed)return -EIO;
 /* Reject any write outside the four exact fields and any risky path. */
 switch(off){
 case 0x46: assert(mask==0x80 && (val==0 || val==0x80)); if(val){assert(pm.mode<=1 && !pm.src && !pm.dtest); if(pin==1)assert(pm.mode==1 && pm.pull==4 && (pm.drive&0x30)==0 && (pm.drive&3));else assert(pm.mode==0 && pm.vin==1 && pm.pull==5);}pm.enabled=!!val;break;
 case 0x40: assert(mask==3 && val<=1);if(val){assert(pin==1 && !pm.src && pm.pull==4 && !pm.dtest);}pm.mode=val;break;
 case 0x41: assert(mask==7 && pin==10 && pm.mode==0);pm.vin=val;break;
 case 0x42: assert(mask==7 && val<=5);pm.pull=val;break;
 default: assert(0);
 }
 if(writes==drift_after)pm.src=0x80;
 return writes==fail_at?-EIO:0;
}
static void abc_pmic_sync(struct pmic_gpio_state*s,unsigned int pin,const struct flame_abc_pmic_state*r){
 assert(locked && abc_pmic_equal(&pm,r));cache_updates++;
}
static void reset_pm(struct flame_abc_pmic_state s){pm=s;writes=cache_updates=locked=fail_at=apply_failed=drift_after=0;claim_ok=1;}
'''
pmic_tests=r'''
static void test_pmic(void){
 struct flame_abc_pmic_state o={.type=0x10,.kind=0x11,.mode=0,.vin=0,.pull=1,.drive=1,.enabled=0,.status=0};
 struct flame_abc_pmic_state t;
 unsigned i,j,k,enabled,mode,vin,pull;
 int n;
 for(i=0;i<2;i++)for(enabled=0;enabled<2;enabled++)for(mode=0;mode<(i?2:1);mode++)for(vin=0;vin<2;vin++)for(pull=0;pull<6;pull++){
  o.enabled=enabled;o.mode=mode;o.vin=vin;o.pull=pull;
  reset_pm(o);t=abc_pmic_target(o,i);assert(!abc_pmic_change(&dev,&gd,i?1:10,&o,false));assert(abc_pmic_equal(&pm,&t));
  n=writes;assert(!abc_pmic_change(&dev,&gd,i?1:10,&o,true));assert(abc_pmic_equal(&pm,&o));assert(!locked);
  for(j=1;j<=n;j++)for(k=0;k<2;k++){
   reset_pm(o);fail_at=j;apply_failed=k;assert(abc_pmic_change(&dev,&gd,i?1:10,&o,false)<0);assert(!locked);
   fail_at=0;assert(!abc_pmic_change(&dev,&gd,i?1:10,&o,true));assert(abc_pmic_equal(&pm,&o));assert(!locked);
  }
  reset_pm(t);assert(!abc_pmic_change(&dev,&gd,i?1:10,&o,true));n=writes;
  for(j=1;j<=n;j++)for(k=0;k<2;k++){
   reset_pm(t);fail_at=j;apply_failed=k;assert(abc_pmic_change(&dev,&gd,i?1:10,&o,true)<0);assert(!locked);
  }
 }
 o.mode=0;o.enabled=1;o.vin=0;o.pull=0;
 reset_pm(o);claim_ok=0;assert(abc_pmic_change(&dev,&gd,1,&o,false)<0);assert(!writes);
 reset_pm(o);pm.src=0x80;assert(abc_pmic_change(&dev,&gd,1,&o,false)<0);assert(!writes);
 reset_pm(o);drift_after=1;assert(abc_pmic_change(&dev,&gd,1,&o,false)<0);
 fail_at=drift_after=0;n=writes;assert(abc_pmic_change(&dev,&gd,1,&o,true)<0 && writes==n);
 o.kind=0x10;reset_pm(o);assert(abc_pmic_change(&dev,&gd,10,&o,false)<0 && !writes);
 o.kind=0x11;o.drive=0x21;reset_pm(o);assert(abc_pmic_change(&dev,&gd,1,&o,false)<0 && !writes);
 o.drive=0;o.src=0;reset_pm(o);assert(abc_pmic_change(&dev,&gd,1,&o,false)<0 && !writes);
 o.drive=1;o.src=0x80;reset_pm(o);assert(abc_pmic_change(&dev,&gd,1,&o,false)<0 && !writes);
 o.src=0;o.status=1;reset_pm(o);assert(abc_pmic_change(&dev,&gd,1,&o,false)<0 && !writes);
 puts("PASS PMIC actual preparation/restore: matrix, fail-before/after each write, restore errors, native ownership and unknown/high states");
}
'''
# Actual native PON prepare/restore and low config helper. Fake hardware pad model:
# assert no high output except intentionally model external high when input.
pon_mock=r'''
#define BIT(x) (1U<<(x))
#define raw_spin_lock_irqsave(l,f) do{(f)=0;}while(0)
#define raw_spin_unlock_irqrestore(l,f) do{(void)(f);}while(0)
struct msm_pingroup{unsigned pull_bit,drv_bit;};
struct soc {struct msm_pingroup groups[50];};
struct msm_pinctrl {struct soc *soc;int lock;};
static struct soc so;static struct msm_pinctrl m={.soc=&so,.lock=0};
static struct flame_abc_pon_state ps;
static int low_writes,fail_low,fail_input,float_input,ctl_fail;
typedef uint32_t u32;
static struct msm_pinctrl *abc_tlmm_provider(struct device*d,unsigned pin){return d==&dev&&(pin==29||pin==41)?&m:0;}
static bool abc_tlmm_claimed(struct msm_pinctrl*p,struct gpio_desc*d,unsigned pin){return d==&gd&&(pin==29||pin==41);}
static struct flame_abc_pon_state abc_tlmm_sample(struct msm_pinctrl*p,unsigned pin){assert(pin==29||pin==41);return ps;}
static u32 msm_readl_ctl(struct msm_pinctrl*p,const struct msm_pingroup*g){return (ps.pull<<g->pull_bit)|(ps.drive<<g->drv_bit)|(ps.oe<<9);}
static void msm_writel_ctl(u32 v,struct msm_pinctrl*p,const struct msm_pingroup*g){if(g==&so.groups[29])assert(ps.oe&&!ps.latch);else assert(g==&so.groups[41]&&!ps.oe);if(ctl_fail)return;ps.pull=v&3;ps.drive=(v>>6)&7;}
static int flame_abc_pon_snapshot(struct device*d,struct flame_abc_pon_state*s){if(d!=&dev)return -ENODEV;*s=ps;return 0;}
static int flame_abc_pon_is(struct device*d,unsigned active){return !ps.mux&&ps.oe&&!ps.pull&&!ps.drive&&ps.latch==active&&ps.sample==active?0:-EPROTO;}
static int gpiod_direction_output_raw(struct gpio_desc*d,int val){assert(d==&gd && val==0);low_writes++;if(fail_low)return -EIO;ps.latch=0;ps.oe=1;ps.sample=0;return 0;}
static int gpiod_direction_input(struct gpio_desc*d){assert(d==&gd && !ps.latch && !ps.sample);ps.oe=0;if(float_input)ps.sample=1;return fail_input?-EIO:0;}
static void reset_pon(struct flame_abc_pon_state s){ps=s;low_writes=fail_low=fail_input=float_input=ctl_fail=0;so.groups[29].pull_bit=0;so.groups[29].drv_bit=6;so.groups[41].pull_bit=0;so.groups[41].drv_bit=6;}
'''
pon_tests=r'''
static void test_pon(void){
 struct flame_abc_pon_state o={.mux=0,.oe=0,.pull=1,.drive=4,.latch=0,.sample=0};
 for(int oe=0;oe<2;oe++)for(int pull=0;pull<2;pull++)for(int drv=0;drv<8;drv++){
  o.oe=oe;o.pull=pull;o.drive=drv;reset_pon(o);
  assert(!flame_abc_pon_prepare(&dev,&gd,&o));assert(!flame_abc_pon_is(&dev,0));
  assert(!flame_abc_pon_restore(&dev,&gd,&o));assert(!memcmp(&o,&ps,sizeof(o)));
 }
 o.oe=0;o.pull=1;o.drive=4;
 reset_pon(o);assert(!flame_abc_pon_prepare(&dev,&gd,&o));float_input=1;
 assert(flame_abc_pon_restore(&dev,&gd,&o)<0);assert(!flame_abc_pon_is(&dev,0));assert(low_writes==2);
 reset_pon(o);assert(!flame_abc_pon_prepare(&dev,&gd,&o));fail_input=1;
 assert(flame_abc_pon_restore(&dev,&gd,&o)<0);assert(!flame_abc_pon_is(&dev,0));assert(low_writes==2);
 reset_pon(o);fail_low=1;assert(flame_abc_pon_prepare(&dev,&gd,&o)<0);assert(!memcmp(&o,&ps,sizeof(o)));
 reset_pon(o);ctl_fail=1;assert(flame_abc_pon_prepare(&dev,&gd,&o)<0);ctl_fail=0;assert(!flame_abc_pon_restore(&dev,&gd,&o));
 o.mux=2;reset_pon(o);assert(flame_abc_pon_prepare(&dev,&gd,&o)<0 && !low_writes);
 o.mux=0;o.sample=1;reset_pon(o);assert(flame_abc_pon_prepare(&dev,&gd,&o)<0 && !low_writes);
 o.sample=0;o.latch=1;reset_pon(o);assert(flame_abc_pon_prepare(&dev,&gd,&o)<0 && !low_writes);
 o.latch=0;o.pull=2;reset_pon(o);assert(flame_abc_pon_prepare(&dev,&gd,&o)<0 && !low_writes);
 puts("PASS exact PON prepare/restore: all safe configs, input-float containment, failed direction & config, high/alternate/refused");
}
'''
intb_tests=r'''
static void test_intb(void){
 struct flame_abc_pon_state old={.mux=0,.oe=0,.pull=0,.drive=7,.latch=1,.sample=1};
 for(int pull=0;pull<4;pull++)for(int drv=0;drv<8;drv++){
  old.pull=pull;old.drive=drv;reset_pon(old);
  assert(!abc_intb_change(&dev,&gd,&old,false));assert(!ps.oe && ps.pull==3 && ps.drive==0 && ps.latch==old.latch);
  assert(!abc_intb_change(&dev,&gd,&old,true));assert(abc_intb_equal(&old,&ps));assert(!low_writes);
 }
 old.oe=1;reset_pon(old);assert(abc_intb_change(&dev,&gd,&old,false)<0 && !low_writes);
 old.oe=0;old.mux=1;reset_pon(old);assert(abc_intb_change(&dev,&gd,&old,false)<0 && !low_writes);
 puts("PASS exact INTB stock input preparation/restore: all known input pulls/drives; output/alternate refused; no output direction");
}
'''
token_mock=r'''
struct task_struct {int id;};struct i2c_adapter{int id;};struct i2c_msg{int id;};
static struct task_struct task,other,*current=&task,*id_xfer_task;
static struct i2c_adapter a,b,*id_xfer_adapter;
static struct i2c_msg msg[2],wrong[2],*id_xfer_msgs;
#define smp_load_acquire(p) (*(p))
#define READ_ONCE(x) (x)
'''
token_tests=r'''
static void test_token(void){
 assert(!flame_abc_id_xfer_allowed(&a,msg,2));
 id_xfer_task=&task;id_xfer_adapter=&a;id_xfer_msgs=msg;
 assert(flame_abc_id_xfer_allowed(&a,msg,2));
 assert(!flame_abc_id_xfer_allowed(&b,msg,2));
 assert(!flame_abc_id_xfer_allowed(&a,wrong,2));
 assert(!flame_abc_id_xfer_allowed(&a,msg,1));
 current=&other;assert(!flame_abc_id_xfer_allowed(&a,msg,2));
 current=&task;id_xfer_task=NULL;assert(!flame_abc_id_xfer_allowed(&a,msg,2));
 puts("PASS actual scoped transfer predicate: no token, wrong task/adapter/messages/count, cleared");
}
'''
text=base+types+'\n'+planner+pmic_mock+extract(pmic,'abc_pmic_step')+extract(pmic,'abc_pmic_change')+pmic_tests+pon_mock+''.join(extract(pon,n) for n in ('abc_pon_pull_drive_low','flame_abc_pon_prepare','abc_pon_contain','flame_abc_pon_restore','abc_intb_change'))+pon_tests+intb_tests+token_mock+extract(cold,'flame_abc_id_xfer_allowed')+token_tests+'int main(void){test_pmic();test_pon();test_intb();test_token();return 0;}\n'
with tempfile.TemporaryDirectory(prefix='abc-native-') as d:
 c=Path(d)/'test.c'; exe=Path(d)/'test';c.write_text(text)
 subprocess.run(['cc','-std=c11','-Wall','-Wextra','-Werror','-Wno-unused-parameter','-Wno-sign-compare',str(c),'-o',str(exe)],check=True)
 subprocess.run([str(exe)],check=True)
