"""Host replay of the Venus initialization waiter, IRQ thread and Coral tables."""
import subprocess
import sys
import tempfile
from pathlib import Path

d=Path(sys.argv[1])
def extract(file,start,end='\n}'):
    s=(d/file).read_text()
    i=s.index(start)
    return s[i:s.index(end,i)+len(end)]+'\n'

code=r"""
#include <assert.h>
#include <errno.h>
#include <pthread.h>
#include <semaphore.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <stdbool.h>
typedef uint32_t u32;
typedef uint8_t u8;
typedef int irqreturn_t;
#define HFI_BUFFER_TYPE_MAX 11
#define HFI_ERR_NONE 0
#define HFI_ERR_SESSION_INVALID_PARAMETER 0x1002
#define HFI_ERR_SYS_INVALID_PARAMETER 2
#define HFI_MSG_SYS_INIT 0x20001
#define HFI_MSG_EVENT_NOTIFY 0x21001
#define HFI_EVENT_SYS_ERROR 1
#define HFI_MSG_SYS_RELEASE_RESOURCE 4
#define HFI_MSG_SYS_PC_PREP 5
#define EVT_SYS_ERROR 6
#define EVT_SYS_WATCHDOG_TIMEOUT 7
#define EVT_SESSION_ERROR 8
#define IRQ_HANDLED 1
#define IRQ_NONE 0
#define WRAPPER_INTR_STATUS_A2HWD_MASK 0x10
#define BIT(n) (1U<<(n))
#define swap(a,b) do {u32 t=(a); (a)=(b); (b)=t;} while(0)
#define IS_SM8150(c) 1
#define mutex_lock pthread_mutex_lock
#define mutex_unlock pthread_mutex_unlock
#define READ_ONCE(v) (v)
#define test_bit(n,p) (__atomic_load_n(p,__ATOMIC_SEQ_CST)&BIT(n))
#define set_bit(n,p) __atomic_fetch_or(p,BIT(n),__ATOMIC_SEQ_CST)
#define test_and_set_bit(n,p) (set_bit(n,p)&BIT(n))
#define complete sem_post
#define reinit_completion(s) do {} while(!1)
#define wait_for_completion_timeout(s,t) wait_done(s)
#define list_for_each_entry(i,l,k) for(i=NULL;i;)
#define dev_err(...) ((void)0)
#define dev_warn(...) ((void)0)
static char report[4200];
#define dev_err_ratelimited(d,...) snprintf(report,sizeof(report),__VA_ARGS__)
#define min_t(t,a,b) ((t)(a)<(t)(b)?(t)(a):(t)(b))
#define __counted_by(a)
#define ALIGNED_SFR_SIZE 4096
#define schedule_delayed_work(...) abort()
#define disable_irq_nosync(i) (++disabled)
#define CORE_INIT 1
#define ARRAY_SIZE(a) (sizeof(a)/sizeof((a)[0]))
#define atomic_read(p) (*(p))
struct device {int x;};
struct venus_core;
struct ops {int (*core_init)(struct venus_core *);void (*event_notify)(void*,int,void*);};
struct venus_inst {sem_t done;struct ops *ops;};
struct venus_resources {int x;};
struct venus_core {pthread_mutex_t lock; sem_t done; struct ops *ops;
 struct device *dev; int state,error,insts_count;u32 sys_error,dump_core;struct venus_resources *res;};
struct venus_hfi_device {struct venus_core *core;u32 irq_status;void *pkt_buf;
 sem_t release_resource,pwr_collapse_prep;struct {void *kva;u32 size;} sfr;};
static struct venus_core c;
static struct venus_hfi_device h={.core=&c};
static sem_t started;
static int disabled,reads,lookups,mode;
static int wait_done(sem_t *s) {
 struct timespec ts;clock_gettime(CLOCK_REALTIME,&ts);ts.tv_sec+=2;
 return sem_timedwait(s,&ts)==0;
}
static int start(struct venus_core *core){sem_post(&started);return 0;}
static struct ops op={start,NULL};
#define to_hfi_priv(core) (&h)
#define venus_iface_msgq_read(h,p) (++reads,1)
#define venus_hfi_core_set_resource(...) abort()
#define venus_process_msg_sys_error(...) abort()
#define venus_flush_debug_queue(...) ((void)0)
#define to_instance(c,id) (++lookups,(struct venus_inst*)NULL)
"""
for name in ['hfi_pkt_hdr','hfi_session_hdr_pkt','hfi_session_pkt','hfi_buffer_requirements']:
    code+=extract('hfi_helper.h','struct '+name+' {','\n};')
for name in ['hfi_msg_session_property_info_pkt','hfi_msg_event_notify_pkt','hfi_msg_sys_init_done_pkt']:
    code+=extract('hfi_msgs.h','struct '+name+' {','\n};')
code+=extract('hfi_cmds.h','struct hfi_sfr {','\n};')
code+=extract('core.c','static void venus_event_notify(')
code+=extract('hfi.c','int hfi_core_init(')
code+=extract('hfi_msgs.c','static unsigned int\nsession_get_prop_buf_req(')
code+=extract('hfi_msgs.c','static unsigned int sm8150_bufreq(')
code+=extract('hfi_msgs.c','struct hfi_done_handler {','\n};')
code+=r"""
static void notify(struct venus_core *core,struct venus_inst *i,void *p){
 assert(!i);venus_event_notify(core,EVT_SYS_ERROR);
}
static const struct hfi_done_handler handlers[]={
 {.pkt=HFI_MSG_EVENT_NOTIFY,.pkt_sz=sizeof(struct hfi_msg_event_notify_pkt),.done=notify}};
#define hfi_process_watchdog_timeout(c) venus_event_notify(c,EVT_SYS_WATCHDOG_TIMEOUT)
"""
code+=extract('hfi_msgs.c','u32 hfi_process_msg_packet(')
code+=extract('hfi_venus.c','static irqreturn_t venus_isr_thread(')
code+=extract('hfi_venus.c','static void venus_sfr_print(')
code+=r"""
static void *fault(void *unused) {
 assert(wait_done(&started));
 if(mode==1) {
  h.irq_status=0x14;
  assert(venus_isr_thread(&c)==IRQ_HANDLED && !reads);
 } else {
  u32 a[]={24,HFI_MSG_EVENT_NOTIFY,0,HFI_EVENT_SYS_ERROR,0,0};
  assert(hfi_process_msg_packet(&c,(void*)a)==HFI_MSG_EVENT_NOTIFY);
 }
 return NULL;
}
int main(void) {
 for(mode=1;mode<=2;mode++) {
  pthread_t t;
  memset(&c,0,sizeof c); c.ops=&op;
  pthread_mutex_init(&c.lock,NULL);
  sem_init(&c.done,0,0); sem_init(&started,0,0);
  assert(!pthread_create(&t,NULL,fault,NULL));
  assert(hfi_core_init(&c)==-EIO);
  pthread_join(t,NULL);
  assert(!c.state && !lookups && c.sys_error && disabled==mode);
  venus_event_notify(&c,EVT_SYS_ERROR); assert(disabled==mode);
  assert(hfi_core_init(&c)==-EIO);
  sem_destroy(&started);sem_destroy(&c.done);pthread_mutex_destroy(&c.lock);
 }
 u32 ev[]={12,HFI_MSG_EVENT_NOTIFY,0};
 assert(!hfi_process_msg_packet(&c,(void*)ev));
 struct hfi_buffer_requirements out[11]={0};
 struct hfi_msg_session_property_info_pkt *p=calloc(1,sizeof(*p)+13*sizeof(*out));
 struct hfi_buffer_requirements *a=(void*)p->data;
 for(int i=0;i<12;i++){a[i].type=i+1;a[i].hold_count=4;a[i].count_min=7;}
 p->num_properties=1;
 p->shdr.hdr.size=sizeof(*p)+11*sizeof(*out);
 assert(session_get_prop_buf_req(p,out)==0x1002);
 assert(!sm8150_bufreq(p,out));
 p->shdr.hdr.size+=sizeof(*out);
 assert(!sm8150_bufreq(p,out));
 assert(out[8].type==10 && out[10].type==12 && out[0].count_min==4 && out[0].hold_count==7);
 a[11].type=1;assert(sm8150_bufreq(p,out)==0x1002);
 a[11].type=32;assert(sm8150_bufreq(p,out)==0x1002);
 p->shdr.hdr.size++;assert(sm8150_bufreq(p,out)==0x1002);
 p->shdr.hdr.size=sizeof(*p)+13*sizeof(*out);assert(sm8150_bufreq(p,out)==0x1002);
 free(p);
 h.sfr.size=4096; h.sfr.kva=malloc(4096);memset(h.sfr.kva,0x41,4096);
 ((struct hfi_sfr*)h.sfr.kva)->buf_size=4096;
 venus_sfr_print(&h);
 assert(strlen(report)==strlen("SFR message from FW: ")+4092+1);
 assert(((u8*)h.sfr.kva)[4095]==0x41);free(h.sfr.kva);
 puts("PASS: watchdog and SYS_ERROR during locked init, retry refusal, short event, 11/12 records, malformed tables, full SFR");
}
"""
with tempfile.TemporaryDirectory() as tmp:
    out=Path(tmp)/'fault'
    subprocess.run(['cc','-pthread','-O1','-fno-strict-aliasing','-fsanitize=address,undefined',
                    '-fno-sanitize-recover=all','-no-pie','-x','c','-','-o',out],input=code,text=True,check=True)
    subprocess.run([out],check=True,timeout=8)
