/* SPDX-License-Identifier: GPL-2.0-only
 * Host harness for production function extraction in fixture.py.
 */
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stddef.h>
#include <stdatomic.h>
#include <pthread.h>
#include <errno.h>
#include <unistd.h>
typedef uint32_t u32;
typedef uint64_t u64;
typedef uint8_t u8;
typedef _Atomic int atomic_t;
#define atomic_read(x) atomic_load(x)
#define atomic_inc(x) ((void)atomic_fetch_add(x,1))
#define atomic_dec(x) ((void)atomic_fetch_sub(x,1))
#define atomic_inc_return(x) (atomic_fetch_add(x,1)+1)
#define READ_ONCE(x) (x)
#define MSG_DONTWAIT 0x40
#define QRTR_TYPE_DATA 1
#define QRTR_TYPE_RESUME_TX 7
#define SOCK_DEAD 1
#define GFP_ATOMIC 0
#define GFP_KERNEL 1
#define le32_to_cpu(x) (x)
#define pr_info_ratelimited(...) ((void)0)
#define pr_warn_ratelimited(...) ((void)0)
struct list_head { struct list_head *next, *prev; };
#define INIT_LIST_HEAD(p) do { (p)->next=(p)->prev=(p); } while(0)
#define container_of(p,t,m) ((t*)((char*)(p)-offsetof(t,m)))
#define list_entry(p,t,m) container_of(p,t,m)
#define list_for_each_entry(p,h,m) \
 for(p=list_entry((h)->next,__typeof__(*p),m); &(p)->m!=(h); p=list_entry((p)->m.next,__typeof__(*p),m))
#define list_for_each_entry_safe(p,n,h,m) \
 for(p=list_entry((h)->next,__typeof__(*p),m),n=list_entry((p)->m.next,__typeof__(*p),m); &(p)->m!=(h); p=n,n=list_entry((n)->m.next,__typeof__(*n),m))
static void list_add_tail(struct list_head *x,struct list_head *h){x->next=h;x->prev=h->prev;h->prev->next=x;h->prev=x;}
static void list_del(struct list_head *x){x->next->prev=x->prev;x->prev->next=x->next;}
struct wait_queue_head { pthread_mutex_t lock; pthread_cond_t cv; };
static _Atomic int blocked;
static void init_waitqueue_head(struct wait_queue_head *w){assert(!pthread_mutex_init(&w->lock,0));assert(!pthread_cond_init(&w->cv,0));}
#define mutex_lock(x) assert(!pthread_mutex_lock(x))
#define mutex_unlock(x) assert(!pthread_mutex_unlock(x))
#define spin_lock_irq(x) mutex_lock(x)
#define spin_unlock_irq(x) mutex_unlock(x)
#define spin_lock_irqsave(x,f) do {(f)=0; (void)(f); mutex_lock(x);}while(0)
#define spin_unlock_irqrestore(x,f) do {(void)(f);mutex_unlock(x);}while(0)
#define wait_event_interruptible_locked_irq(w,c) ({if (!(c)) atomic_fetch_add(&blocked,1); while (!(c)) assert(!pthread_cond_wait(&(w).cv,&(w).lock)); 0;})
static void wake_up_interruptible_all(struct wait_queue_head*w){mutex_lock(&w->lock);pthread_cond_broadcast(&w->cv);mutex_unlock(&w->lock);}
struct sk_buff { unsigned char cb[48]; void *data; size_t len; };
struct sock { bool sk_kern_sock; atomic_t refs; atomic_t dead; atomic_t delivered; u32 src_node,src_port; int queue_error; };
struct qrtr_sock { struct sock sk; atomic_t legacy_waiters; };
static struct qrtr_sock *qrtr_sk(struct sock *s){return (struct qrtr_sock *)s;}
#define sock_flag(s,f) atomic_load(&(s)->dead)
static void sock_hold(struct sock*s){assert(atomic_fetch_add(&s->refs,1)>0);}
static void sock_put(struct sock*s){assert(atomic_fetch_sub(&s->refs,1)>1);}
struct qrtr_ctrl_pkt { u32 cmd; struct {u32 node,port;} client; };
/* EXTRACT_STRUCTS */
struct xarray { int n; struct {unsigned long key;void*val;} e[300]; };
static void *xa_load(struct xarray*a,unsigned long key){for(int i=0;i<a->n;i++)if(a->e[i].key==key)return a->e[i].val;return NULL;}
static int xa_store(struct xarray*a,unsigned long key,void*v,int flags){(void)flags;assert(!xa_load(a,key));assert(a->n<300);a->e[a->n].key=key;a->e[a->n++].val=v;return 0;}
#define xa_err(x) (x)
#define xa_for_each(a,i,p) for((i)=0;(i)<(unsigned)(a)->n && ((p)=(a)->e[i].val);(i)++)
struct qrtr_node { bool legacy_flow; atomic_t legacy_waiters; unsigned int nid; void *ep; pthread_mutex_t qrtr_tx_lock; struct xarray qrtr_tx_flow; struct list_head item; };
static pthread_mutex_t qrtr_node_lock=PTHREAD_MUTEX_INITIALIZER;
static struct list_head qrtr_all_nodes;
static atomic_t allocations, skbs;
static int fail_kzalloc,fail_skb;
static void*kzalloc(size_t n,int flags){(void)flags;if(fail_kzalloc){--fail_kzalloc;return NULL;}void*p=calloc(1,n);assert(p);atomic_inc(&allocations);return p;}
static void kfree(void*p){if(p){atomic_dec(&allocations);free(p);}}
static struct sk_buff*alloc_skb(size_t len,int flags){(void)flags;if(fail_skb){--fail_skb;return NULL;}struct sk_buff*b=calloc(1,sizeof(*b));assert(b);b->len=len;if(len){b->data=calloc(1,len);assert(b->data);}atomic_inc(&skbs);return b;}
static void kfree_skb(struct sk_buff*b){if(b){free(b->data);free(b);atomic_dec(&skbs);}}
#define consume_skb(b) kfree_skb(b)
static int sock_queue_rcv_skb(struct sock*s,struct sk_buff*b){
 if(s->queue_error)return s->queue_error;
 struct qrtr_cb *cb=(struct qrtr_cb*)b->cb;
 assert(b->len==0 && cb->type==QRTR_TYPE_RESUME_TX && !cb->confirm_rx);
 s->src_node=cb->src_node;s->src_port=cb->src_port;atomic_inc(&s->delivered);
 kfree_skb(b); return 0;
}
/* EXTRACT_FUNCTIONS */
static void setup(struct qrtr_node*n,bool legacy){
 memset(n,0,sizeof(*n));n->legacy_flow=legacy;n->nid=7;n->ep=n;assert(!pthread_mutex_init(&n->qrtr_tx_lock,0));INIT_LIST_HEAD(&n->item);list_add_tail(&n->item,&qrtr_all_nodes);
}
static void cleanup(struct qrtr_node*n){
 n->ep=NULL;struct qrtr_tx_flow*f;unsigned long i;
 xa_for_each(&n->qrtr_tx_flow,i,f){spin_lock_irq(&f->resume_tx.lock);qrtr_legacy_clear_flow(n,f);spin_unlock_irq(&f->resume_tx.lock);assert(!f->legacy_count);pthread_cond_destroy(&f->resume_tx.cv);pthread_mutex_destroy(&f->resume_tx.lock);kfree(f);}
 assert(atomic_read(&n->legacy_waiters)==0);list_del(&n->item);pthread_mutex_destroy(&n->qrtr_tx_lock);
}
static void sock_init(struct qrtr_sock*s){memset(s,0,sizeof(*s));atomic_store(&s->sk.refs,1);}
static void ack(struct qrtr_node*n,u32 cmd,u32 id,u32 port){struct sk_buff*b=alloc_skb(sizeof(struct qrtr_ctrl_pkt),GFP_ATOMIC);assert(b);struct qrtr_ctrl_pkt*p=b->data;p->cmd=cmd;p->client.node=id;p->client.port=port;qrtr_tx_resume(n,b);}
static int send(struct qrtr_node*n,struct qrtr_sock*s,int id,int port,int flags){return qrtr_tx_wait(n,id,port,QRTR_TYPE_DATA,&s->sk,flags);}
static struct qrtr_tx_flow*flow(struct qrtr_node*n,u32 id,u32 port){return xa_load(&n->qrtr_tx_flow,(u64)id<<32|port);}
static void fill(struct qrtr_node*n,struct qrtr_sock*s,int id,int port){for(int i=1;i<=10;i++)assert(send(n,s,id,port,MSG_DONTWAIT)==(i==5));}
struct thread_args {struct qrtr_node*n;struct qrtr_sock*s;int id,port,flags,ret;atomic_t done;};
static void*send_thread(void*x){struct thread_args*a=x;a->ret=send(a->n,a->s,a->id,a->port,a->flags);atomic_inc(&a->done);return 0;}
static void test_blocking(bool legacy,bool kernel,int id,int flags){
 struct qrtr_node n;struct qrtr_sock s;setup(&n,legacy);sock_init(&s);s.sk.sk_kern_sock=kernel;fill(&n,&s,id,1);
 int was=atomic_load(&blocked);struct thread_args a={.n=&n,.s=&s,.id=id,.port=1,.flags=flags};pthread_t th;
 assert(!pthread_create(&th,0,send_thread,&a));for(int i=0;i<1000 && atomic_load(&blocked)==was;i++)usleep(1000);
 assert(atomic_load(&blocked)==was+1&&!atomic_read(&a.done));
 ack(&n,QRTR_TYPE_RESUME_TX,id,1);assert(!pthread_join(th,0));assert(a.ret==0&&atomic_read(&a.done)==1&&!atomic_read(&s.sk.delivered)&&atomic_read(&s.sk.refs)==1);
 cleanup(&n);
}
int main(void){
 INIT_LIST_HEAD(&qrtr_all_nodes);
 struct qrtr_node n;struct qrtr_sock a,b;setup(&n,true);sock_init(&a);sock_init(&b);
 fill(&n,&a,7,30);struct qrtr_tx_flow*f=flow(&n,7,30);assert(f&&f->pending==10);
 assert(send(&n,&a,7,30,MSG_DONTWAIT)==-EAGAIN);
 assert(send(&n,&a,7,30,MSG_DONTWAIT)==-EAGAIN);
 assert(send(&n,&b,7,30,MSG_DONTWAIT)==-EAGAIN);
 assert(f->pending==10&&f->legacy_count==2&&atomic_read(&a.sk.refs)==2&&atomic_read(&b.sk.refs)==2);
 ack(&n,QRTR_TYPE_RESUME_TX,7,31);ack(&n,QRTR_TYPE_DATA,7,30);
 assert(f->pending==10&&f->legacy_count==2&&!atomic_read(&a.sk.delivered));
 ack(&n,QRTR_TYPE_RESUME_TX,7,30);assert(!f->pending&&!f->legacy_count&&a.sk.src_node==7&&a.sk.src_port==30&&b.sk.src_node==7&&b.sk.src_port==30);
 assert(atomic_read(&a.sk.delivered)==1&&atomic_read(&b.sk.delivered)==1&&atomic_read(&a.sk.refs)==1&&atomic_read(&b.sk.refs)==1);
 ack(&n,QRTR_TYPE_RESUME_TX,7,30);assert(atomic_read(&a.sk.delivered)==1);
 /* Cancellation and real transport failure must not create a credit. */
 fill(&n,&a,7,30);assert(send(&n,&a,7,30,MSG_DONTWAIT)==-EAGAIN);qrtr_legacy_cancel_socket(&a.sk);
 assert(!f->legacy_count&&atomic_read(&a.sk.refs)==1);
 ack(&n,QRTR_TYPE_RESUME_TX,7,30);assert(atomic_read(&a.sk.delivered)==1);
 fill(&n,&a,7,30);
 fail_kzalloc=1;assert(send(&n,&a,7,30,MSG_DONTWAIT)==-ENOMEM);
 fail_skb=1;assert(send(&n,&a,7,30,MSG_DONTWAIT)==-ENOMEM);
 assert(!f->legacy_count&&!atomic_read(&n.legacy_waiters)&&atomic_read(&a.sk.refs)==1);
 assert(send(&n,&a,7,30,MSG_DONTWAIT)==-EAGAIN);
 qrtr_tx_flow_failed(&n,7,30);assert(atomic_read(&a.sk.delivered)==1&&f->tx_failed);
 assert(send(&n,&b,7,30,MSG_DONTWAIT)==1&&!f->tx_failed);
 a.sk.queue_error=-ENOBUFS;ack(&n,QRTR_TYPE_RESUME_TX,7,30);
 assert(atomic_read(&a.sk.delivered)==1&&!f->legacy_count&&atomic_read(&a.sk.refs)==1);
 cleanup(&n);assert(!atomic_read(&allocations)&&!atomic_read(&skbs));
 puts("PASS real matching credit / dedup / wrong command, key / cancel / failed-queue, allocator rollback / failed confirm");
 /* Distinct flow/node waiter bounds, then endpoint teardown drops all. */
 setup(&n,true);struct qrtr_sock clients[257];for(int i=0;i<257;i++)sock_init(&clients[i]);
 for(int j=0;j<4;j++){fill(&n,&a,7,100+j);for(int i=0;i<64;i++)assert(send(&n,&clients[j*64+i],7,100+j,MSG_DONTWAIT)==-EAGAIN);assert(send(&n,&clients[256],7,100+j,MSG_DONTWAIT)==-ENOBUFS);}
 assert(atomic_read(&n.legacy_waiters)==256);fill(&n,&a,7,200);assert(send(&n,&clients[256],7,200,MSG_DONTWAIT)==-ENOBUFS);
 cleanup(&n);for(int i=0;i<257;i++)assert(atomic_read(&clients[i].sk.refs)==1&&!atomic_read(&clients[i].sk.delivered));
 puts("PASS 64/flow, 256/node bounds / teardown no synthetic credit");
 test_blocking(false,false,7,MSG_DONTWAIT);test_blocking(true,false,8,MSG_DONTWAIT);test_blocking(true,true,7,MSG_DONTWAIT);test_blocking(true,false,7,0);
 assert(!atomic_read(&allocations)&&!atomic_read(&skbs));puts("PASS non-target endpoint / bridged alias / kernel socket / blocking caller unchanged");
 return 0;
}
