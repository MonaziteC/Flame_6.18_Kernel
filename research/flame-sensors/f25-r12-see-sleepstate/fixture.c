#include <assert.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
typedef uint32_t u32;
typedef int irqreturn_t;
#define BIT(n) (UINT32_C(1)<<(n))
#define IRQ_WAKE_THREAD 2
#define PM_SUSPEND_PREPARE 3
#define PM_POST_SUSPEND 4
#define NOTIFY_DONE 0
#define container_of(p,t,m) ((t *)((char *)(p)-offsetof(t,m)))
#define dev_info_ratelimited(...) do{}while(0)
#define dev_err(...) do{}while(0)
struct smp2p_entry { u32 val; };
struct notifier_block { int x; };
struct qcom_smp2p {
 bool flame_see;
 struct smp2p_entry *flame_sleep_out,*flame_sleep_in;
 struct notifier_block flame_sleep_nb;
 void *flame_see_ws,*dev;
};
static unsigned sleeps, wake_events, parent_wakes, updates;
static int io_error;
static struct smp2p_entry *out;
static int smp2p_update_bits(struct smp2p_entry *entry,u32 mask,u32 value)
{
 assert(entry==out && mask==BIT(12) && !(value&~mask));
 updates++;if(io_error)return io_error;
 entry->val=(entry->val&~mask)|value;return 0;
}
static int notifier_from_errno(int n){assert(n<0);return -n;}
static void usleep_range(unsigned a,unsigned b)
{
 assert(a==10000 && b==10500 && !(out->val&BIT(12)));sleeps++;
}
static void __pm_wakeup_event(void *ws,unsigned ms){assert(ws==(void*)1 && ms==200);wake_events++;}
static void pm_stay_awake(void *dev){assert(dev==(void*)2);parent_wakes++;}
/* CANDIDATE */
int main(void)
{
 const char *model="Google Pixel 4";
 assert(flame_sleepstate_match(true,true,model,true,0,3,481,430));
 assert(!flame_sleepstate_match(false,true,model,true,0,3,481,430));
 assert(!flame_sleepstate_match(true,false,model,true,0,3,481,430));
 assert(!flame_sleepstate_match(true,true,NULL,true,0,3,481,430));
 assert(!flame_sleepstate_match(true,true,"Google Pixel 4 XL",true,0,3,481,430));
 assert(!flame_sleepstate_match(true,true,model,false,0,3,481,430));
 assert(!flame_sleepstate_match(true,true,model,true,1,3,481,430));
 assert(!flame_sleepstate_match(true,true,model,true,0,2,481,430));
 assert(!flame_sleepstate_match(true,true,model,true,0,3,430,481));
 assert(!flame_sleepstate_match(true,true,model,true,0,3,481,428));
 struct smp2p_entry a={.val=0xa5a55a5a},b={},other={};
 struct qcom_smp2p x={.flame_see=true,.flame_sleep_out=&a,.flame_sleep_in=&b,
                       .flame_see_ws=(void*)1,.dev=(void*)2};
 out=&a;u32 preserved=a.val&~BIT(12);
 assert(!flame_sleepstate_write(&x,true) && a.val==(preserved|BIT(12)));
 for(unsigned i=0;i<100;i++){
   assert(!flame_sleepstate_pm_notifier(&x.flame_sleep_nb,PM_SUSPEND_PREPARE,NULL));
   assert(a.val==preserved);
   /* POST represents both actual suspend exit and PM robust/freezer rollback. */
   assert(!flame_sleepstate_pm_notifier(&x.flame_sleep_nb,PM_POST_SUSPEND,NULL));
   assert(a.val==(preserved|BIT(12)));
 }
 assert(sleeps==100 && updates==201);
 assert(!flame_sleepstate_pm_notifier(&x.flame_sleep_nb,99,NULL)&&updates==201);
 io_error=-5;
 assert(flame_sleepstate_pm_notifier(&x.flame_sleep_nb,PM_SUSPEND_PREPARE,NULL)==5);
 assert(sleeps==100 && a.val==(preserved|BIT(12)));io_error=0;
 assert(flame_sleepstate_parent_irq(42,&x)==IRQ_WAKE_THREAD && parent_wakes==1);
 flame_sleepstate_in_event(&x,&other,BIT(0),BIT(0));assert(!wake_events);
 flame_sleepstate_in_event(&x,&b,BIT(12),BIT(12));assert(!wake_events);
 flame_sleepstate_in_event(&x,&b,BIT(0),0);assert(!wake_events);
 flame_sleepstate_in_event(&x,&b,0,BIT(0));assert(!wake_events);
 x.flame_see=false;flame_sleepstate_in_event(&x,&b,1,1);assert(!wake_events);
 x.flame_see=true;flame_sleepstate_in_event(&x,&b,1,1);assert(wake_events==1);
 flame_sleepstate_in_event(&x,&b,BIT(8)|1,BIT(8)|1);assert(wake_events==2);
 printf("PASS board scope/100 PREPARE+POST pairs/failure/fake-edge negatives; real functions with host mocks only\\n");
}
