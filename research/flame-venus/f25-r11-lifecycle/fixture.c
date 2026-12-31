/* SPDX-License-Identifier: GPL-2.0-only
 * Host fixture: test exact production control flow with modeled existing
 * kernel APIs, never substitute for actual firmware lifecycle proof.
 */
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stddef.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <errno.h>
typedef uint32_t u32;
#define container_of(p,t,m) ((t*)((char*)(p)-offsetof(t,m)))
#define READ_ONCE(x) (x)
#define WRITE_ONCE(x,v) ((x)=(v))
#define test_bit(i,p) (!!(*(p)&(1UL<<(i))))
#define TIMEOUT 1000
#define HFI_ERR_NONE 0
#define HFI_FLUSH_ALL 0x1000004
#define HFI_EVENT_DATA_SEQUENCE_CHANGED_SUFFICIENT_BUF_RESOURCES 1
#define INST_UNINIT 2
#define INST_INIT 3
#define INST_LOAD_RESOURCES 4
#define INST_START 5
#define INST_STOP 6
#define INST_RELEASE_RESOURCES 7
#define VENUS_DEC_STATE_INIT 8
#define VENUS_DEC_STATE_DEINIT 9
enum flame_session_outcome {
 FLAME_SESSION_NONE,FLAME_SESSION_END,FLAME_SESSION_ABORT,
 FLAME_SESSION_PAS_STOPPED,FLAME_SESSION_QUARANTINED
};
typedef int spinlock_t;
struct mutex {int held;};
static void mutex_lock(struct mutex*m){assert(!m->held);m->held=1;}
static void mutex_unlock(struct mutex*m){assert(m->held);m->held=0;}
#define spin_lock_irqsave(p,f) do{(f)=0;(void)(f);assert(!*(p));*(p)=1;}while(0)
#define spin_unlock_irqrestore(p,f) do{(void)(f);assert(*(p));*(p)=0;}while(0)
struct work_struct {bool queued;};
static void schedule_work(struct work_struct*w){w->queued=true;}
struct completion {bool done;};
struct list_head {struct list_head *next,*prev;};
#define INIT_LIST_HEAD(h) do{(h)->next=(h)->prev=(h);}while(0)
#define list_entry(p,t,m) container_of(p,t,m)
#define list_for_each_entry_safe(p,n,h,m) for(p=list_entry((h)->next,__typeof__(*p),m),n=list_entry((p)->m.next,__typeof__(*n),m); &(p)->m!=(h);p=n,n=list_entry((n)->m.next,__typeof__(*n),m))
static void list_del_init(struct list_head*p){p->next->prev=p->prev;p->prev->next=p->next;INIT_LIST_HEAD(p);}
static void list_add_tail(struct list_head*p,struct list_head*h){p->next=h;p->prev=h->prev;h->prev->next=p;h->prev=p;}
struct hfi_event_data {u32 event_type,error,width,height;};
struct venus_core {bool iris,flame_pas_live;unsigned long sys_error;unsigned int irq;void*dev;};
#define IS_IRIS1(c) ((c)->iris)
struct venus_inst {
 struct mutex lock;struct venus_core*core;u32 state,codec_state,error;
 bool flame_session_live,flame_tearing_down,session_error,core_acquired;
 int flame_first_error,flame_release_outcome;
 u32 flame_expected_pkt,flame_expected_arg,flame_reply_error;
 struct completion done,flame_session_done;
 spinlock_t flame_source_lock;struct work_struct flame_source_work;
 struct hfi_event_data flame_source_event;
 u32 flame_source_epoch,flame_source_event_epoch;
 bool flame_source_pending,flame_source_accepting,flame_source_seen;
 struct list_head dpbbufs,registeredbufs,delayed_process;
 unsigned int streamon_out,streamon_cap;
};
struct intbuf {struct list_head list;};
struct venus_buffer {struct list_head reg_list,ref_list;};
static int event_count,event_error,queue_errors,irq_sync_count,release_logs,failed_logs;
static int cmd_flush,cmd_stop,cmd_unload,cmd_unset_out,cmd_unset_int,cmd_end,cmd_abort,pas_calls,force_frees,dpb_frees;
static int fail_flush,fail_stop,fail_unload,fail_unset_out,fail_unset_int,fail_end,fail_abort,fail_pas,fail_power;
static int ownership_proof;
static bool enqueue_during_flush;
static struct venus_inst *active;
#define dev_info(dev,fmt,...) do{if(0)fprintf(stderr,fmt,##__VA_ARGS__);if(strstr(fmt,"outcome=END status=0"))release_logs++;}while(0)
#define dev_err(dev,fmt,...) do{if(0)fprintf(stderr,fmt,##__VA_ARGS__);if(strstr(fmt,"release outcome="))failed_logs++;}while(0)
static void venus_flame_record_error(struct venus_inst*i,int ret){if(ret<0&&!i->flame_first_error)i->flame_first_error=ret;}
static void venus_helper_vb2_queue_error(struct venus_inst*i){++queue_errors;}
static void vdec_event_change_locked(struct venus_inst*i,struct hfi_event_data*ev,bool sufficient){assert(i->lock.held);assert(i->flame_session_live);++event_count;event_error=ev->error;if(ev->error||!ev->width||!ev->height)venus_flame_record_error(i,-EPROTO);}
static int venus_flame_fault_shutdown(struct venus_core*c){c->sys_error=1;if(!c->flame_pas_live)return 0;if(fail_pas)return fail_pas;++pas_calls;c->flame_pas_live=false;ownership_proof=FLAME_SESSION_PAS_STOPPED;return 0;}
static int wait_for_completion_timeout(struct completion*c,int n){assert(n==1000);return c->done;}
/* WORKER */
static void synchronize_irq(unsigned int irq){assert(active->flame_tearing_down);++irq_sync_count;}
static int hfi_session_stop(struct venus_inst*i){assert(i->state==INST_START);++cmd_stop;if(fail_stop)return fail_stop;i->state=INST_STOP;return 0;}
static int hfi_session_unload_res(struct venus_inst*i){assert(i->state==INST_STOP);++cmd_unload;if(fail_unload)return fail_unload;i->state=INST_RELEASE_RESOURCES;return 0;}
static int venus_helper_unregister_bufs(struct venus_inst*i){++cmd_unset_out;return fail_unset_out;}
static int venus_helper_intbufs_free(struct venus_inst*i){++cmd_unset_int;return fail_unset_int;}
static int hfi_session_deinit(struct venus_inst*i){++cmd_end;if(fail_end)return fail_end;assert(i->state==INST_INIT||i->state==INST_RELEASE_RESOURCES);i->state=INST_UNINIT;ownership_proof=FLAME_SESSION_END;return 0;}
static int hfi_session_abort(struct venus_inst*i){++cmd_abort;if(fail_abort)return fail_abort;ownership_proof=FLAME_SESSION_ABORT;return 0;}
static int intbufs_unset_buffers(struct venus_inst*i,bool force){assert(force&&ownership_proof&&!i->flame_session_live&&irq_sync_count);++force_frees;return 0;}
static void free_dpb_buf(struct venus_inst*i,struct intbuf*b){assert(ownership_proof&&!i->flame_session_live);list_del_init(&b->list);++dpb_frees;}
static void venus_helper_free_dpb_bufs(struct venus_inst*i){}
static int venus_pm_load_scale(struct venus_inst*i){return 0;}
static int venus_pm_release_core(struct venus_inst*i){return 0;}
static int vdec_pm_get(struct venus_inst*i){return fail_power;}
static int vdec_pm_put(struct venus_inst*i,bool autosuspend){return 0;}
static int hfi_session_flush(struct venus_inst*i,u32 type,bool block){
 assert(type==HFI_FLUSH_ALL&&block&&i->lock.held);++cmd_flush;
 if(enqueue_during_flush){struct hfi_event_data e={.event_type=1,.error=0,.width=320,.height=240};vdec_flame_source_enqueue(i,&e);}
 if(fail_flush){i->flame_expected_pkt=0x221006;i->flame_expected_arg=4;i->flame_reply_error=0; i->flame_session_done.done=false;assert(wait_session_msg(i)==-ETIMEDOUT);return fail_flush;}
 return 0;
}
#define V4L2_BUF_TYPE_VIDEO_OUTPUT_MPLANE 10
#define V4L2_BUF_TYPE_VIDEO_CAPTURE_MPLANE 9
#define VB2_BUF_STATE_ERROR 5
struct vb2_queue {struct venus_inst*inst;unsigned int type;};
static struct venus_inst*vb2_get_drv_priv(struct vb2_queue*q){return q->inst;}
static int bufs_done;
static void venus_helper_buffers_done(struct venus_inst*i,unsigned int type,int state){assert(i->lock.held&&state==VB2_BUF_STATE_ERROR);++bufs_done;}
static int vdec_pm_get_put(struct venus_inst*i){return 0;}
static int vdec_stop_capture(struct venus_inst*i){return 0;}
static int vdec_stop_output(struct venus_inst*i){return 0;}
/* RELEASE */
struct file {struct venus_inst*i;};
#define to_inst(f) ((f)->i)
enum v4l2_buf_type {CAP=1,OUT=2};
struct v4l2_requestbuffers {u32 count;};
struct v4l2_buffer {int dummy;};
static int base_ioctl_rc,ioctl_calls;
static int v4l2_m2m_ioctl_streamoff(struct file*f,void*fh,enum v4l2_buf_type t){++ioctl_calls;return base_ioctl_rc;}
static int v4l2_m2m_ioctl_reqbufs(struct file*f,void*fh,struct v4l2_requestbuffers*r){++ioctl_calls;return base_ioctl_rc;}
static int v4l2_m2m_ioctl_qbuf(struct file*f,void*fh,struct v4l2_buffer*b){++ioctl_calls;return base_ioctl_rc;}
static int v4l2_m2m_ioctl_streamon(struct file*f,void*fh,enum v4l2_buf_type t){++ioctl_calls;return base_ioctl_rc;}
/* IOCTL */
static struct venus_inst ins;static struct venus_core core;
static void setup(void){
 memset(&ins,0,sizeof(ins));memset(&core,0,sizeof(core));active=&ins;core.iris=true;core.flame_pas_live=true;ins.core=&core;ins.state=INST_START;ins.codec_state=VENUS_DEC_STATE_INIT;ins.flame_session_live=true;ins.streamon_out=1;
 INIT_LIST_HEAD(&ins.dpbbufs);INIT_LIST_HEAD(&ins.registeredbufs);INIT_LIST_HEAD(&ins.delayed_process);
 event_count=event_error=queue_errors=irq_sync_count=release_logs=failed_logs=bufs_done=0;
 cmd_flush=cmd_stop=cmd_unload=cmd_unset_out=cmd_unset_int=cmd_end=cmd_abort=pas_calls=force_frees=dpb_frees=0;
 fail_flush=fail_stop=fail_unload=fail_unset_out=fail_unset_int=fail_end=fail_abort=fail_pas=fail_power=0;ownership_proof=0;enqueue_during_flush=false;base_ioctl_rc=ioctl_calls=0;
 vdec_flame_source_arm(&ins);
}
int main(void){
 struct hfi_event_data ev={.event_type=1,.width=320,.height=240,.error=0};
 setup();mutex_lock(&ins.lock);vdec_flame_source_enqueue(&ins,&ev);assert(ins.flame_source_work.queued&&!event_count);mutex_unlock(&ins.lock);
 ev.width=0;vdec_flame_source_work(&ins.flame_source_work);assert(event_count==1&&event_error==0);
 setup();ev.width=320;ev.error=77;vdec_flame_source_enqueue(&ins,&ev);ev.error=0;vdec_flame_source_work(&ins.flame_source_work);assert(event_count==1&&event_error==77);
 setup();vdec_flame_source_enqueue(&ins,&ev);vdec_flame_source_enqueue(&ins,&ev);assert(ins.session_error&&ins.flame_first_error==-EOPNOTSUPP&&queue_errors==1);vdec_flame_source_work(&ins.flame_source_work);assert(!event_count);
 setup();vdec_flame_source_enqueue(&ins,&ev);enqueue_during_flush=true;
 struct intbuf dpb;struct venus_buffer vb;INIT_LIST_HEAD(&dpb.list);INIT_LIST_HEAD(&vb.reg_list);INIT_LIST_HEAD(&vb.ref_list);list_add_tail(&dpb.list,&ins.dpbbufs);list_add_tail(&vb.reg_list,&ins.registeredbufs);list_add_tail(&vb.ref_list,&ins.delayed_process);
 struct vb2_queue oq={&ins,V4L2_BUF_TYPE_VIDEO_OUTPUT_MPLANE},cq={&ins,V4L2_BUF_TYPE_VIDEO_CAPTURE_MPLANE};vdec_stop_streaming(&oq);assert(bufs_done==2&&!ins.flame_session_live&&ins.flame_release_outcome==FLAME_SESSION_END&&release_logs==1&&cmd_flush==1&&cmd_stop==1&&cmd_unload==1&&cmd_end==1&&force_frees==1&&dpb_frees==1&&!pas_calls);
 vdec_flame_source_work(&ins.flame_source_work);assert(!event_count);vdec_stop_streaming(&cq);assert(cmd_flush==1&&cmd_end==1&&bufs_done==4);
 struct file file={.i=&ins};struct v4l2_requestbuffers req={.count=0};struct v4l2_buffer buf={0};
 assert(!vdec_streamoff_ioctl(&file,0,OUT)&&!vdec_reqbufs_ioctl(&file,0,&req));req.count=4;assert(vdec_reqbufs_ioctl(&file,0,&req)==-EPIPE&&vdec_qbuf_ioctl(&file,0,&buf)==-EPIPE&&vdec_streamon_ioctl(&file,0,OUT)==-EPIPE);
 setup();ins.state=INST_UNINIT;ins.flame_session_live=false;vdec_session_release(&ins);assert(!cmd_end&&!cmd_abort&&!pas_calls&&!release_logs);
 setup();ins.state=INST_INIT;vdec_session_release(&ins);assert(!cmd_flush&&!cmd_stop&&!cmd_unload&&cmd_end==1&&release_logs==1);
 setup();fail_flush=-ETIMEDOUT;enqueue_during_flush=true;vdec_stop_streaming(&oq);assert(ins.flame_first_error==-ETIMEDOUT&&ins.flame_release_outcome==FLAME_SESSION_PAS_STOPPED&&pas_calls==1&&!cmd_end&&!cmd_abort&&force_frees==1&&!release_logs);vdec_session_release(&ins);assert(pas_calls==1&&failed_logs==1);req.count=0;assert(vdec_streamoff_ioctl(&file,0,OUT)==-ETIMEDOUT&&vdec_reqbufs_ioctl(&file,0,&req)==-ETIMEDOUT);
 setup();fail_stop=-EINVAL;vdec_session_release(&ins);assert(ins.flame_first_error==-EINVAL&&cmd_abort==1&&ins.flame_release_outcome==FLAME_SESSION_ABORT&&!release_logs&&!pas_calls);
 setup();fail_end=-EIO;fail_abort=-ETIMEDOUT;fail_pas=-EBUSY;vdec_session_release(&ins);assert(ins.flame_session_live&&ins.flame_first_error==-EIO&&ins.flame_release_outcome==FLAME_SESSION_QUARANTINED&&!force_frees&&!release_logs&&cmd_abort==1);vdec_session_release(&ins);assert(cmd_abort==1);
 setup();ins.flame_expected_pkt=7;ins.flame_session_done.done=true;ins.flame_reply_error=0;assert(!wait_session_msg(&ins)&&!ins.flame_expected_pkt&&!pas_calls);
 setup();ins.flame_expected_pkt=7;ins.flame_session_done.done=true;ins.flame_reply_error=0x66;assert(wait_session_msg(&ins)==-EIO&&ins.flame_first_error==-EIO&&pas_calls==1&&!ins.flame_expected_pkt);
 puts("PASS copied event/IRQ nonlocking/epoch stop/duplicate rejection; true END/ABORT/PAS/QUARANTINE, sticky ioctl errors, one teardown, exact timeout");
 return 0;
}
