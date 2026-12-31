#include <assert.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
typedef uint32_t u32;
typedef uint8_t u8;
#define SMP2P_MAX_ENTRY 16
#define SMP2P_MAX_ENTRY_NAME 16
#define READ_ONCE(x) (x)
#define readl(x) (*(x))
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
struct smp2p_smem_item { unsigned int valid_entries; struct { u8 name[16]; u32 value; } entries[16]; };
struct notifier_block { int x; };
struct qcom_smp2p {
 bool flame_see;
 struct smp2p_entry *flame_sleep_out,*flame_sleep_in;
 struct notifier_block flame_sleep_nb;
 void *flame_see_ws,*dev;
 struct smp2p_smem_item *in;
 size_t flame_in_size;
 bool flame_see_seen,flame_see_high;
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
 struct smp2p_entry a={.val=0xa5a55a5a},b={};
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
 struct smp2p_smem_item m={.valid_entries=2};
 x.in=&m;x.flame_in_size=sizeof(m);
 memcpy(m.entries[0].name,"other",6);m.entries[0].value=1;
 memcpy(m.entries[1].name,"sleepstate_see",15);m.entries[1].value=BIT(12);
 flame_sleepstate_scan(&x);assert(!wake_events);
 m.entries[1].value=1;flame_sleepstate_scan(&x);assert(wake_events==1);
 flame_sleepstate_scan(&x);assert(wake_events==1);
 m.entries[1].value=0;flame_sleepstate_scan(&x);assert(wake_events==1);
 m.entries[1].value=1;flame_sleepstate_scan(&x);assert(wake_events==2);
 /* SSR reuses old named slot for foreign entry, must not generate wake. */
 memcpy(m.entries[1].name,"foreign_______",15);m.entries[1].value=1;
 flame_sleepstate_scan(&x);assert(wake_events==2 && !x.flame_see_seen);
 memcpy(m.entries[0].name,"sleepstate_see",15);m.entries[0].value=0;
 flame_sleepstate_scan(&x);assert(wake_events==2 && x.flame_see_seen);
 m.entries[0].value=1;flame_sleepstate_scan(&x);assert(wake_events==3);
 memcpy(m.entries[1].name,"sleepstate_see",15);
 flame_sleepstate_scan(&x);assert(wake_events==3 && !x.flame_see_seen);
 m.valid_entries=17;flame_sleepstate_scan(&x);assert(wake_events==3);
 m.valid_entries=1;x.flame_in_size=offsetof(struct smp2p_smem_item,entries)+sizeof(m.entries[0])-1;
 flame_sleepstate_scan(&x);assert(wake_events==3);
 x.flame_in_size=sizeof(m);flame_sleepstate_scan(&x);assert(wake_events==4);
 x.flame_see=false;m.entries[0].value=0;flame_sleepstate_scan(&x);
 m.entries[0].value=1;flame_sleepstate_scan(&x);assert(wake_events==4);
 printf("PASS board scope/100 PREPARE+POST pairs/failure/fake-edge negatives; real functions with host mocks only\\n");
}
