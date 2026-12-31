/* SPDX-License-Identifier: GPL-2.0-only
 * Host-only simulations for extracted real production control flow.
 */
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdlib.h>
#include <stdio.h>
#include <string.h>
#include <errno.h>
#include <limits.h>
typedef uint32_t u32;
typedef uint16_t __le16;
typedef uint32_t __le32;
#define __packed __attribute__((packed))
#define GFP_KERNEL 0
#define MSG_DONTWAIT 0x40
#define QRTR_TYPE_DATA 1
#define QRTR_TYPE_RESUME_TX 7
#define QRTR_PROTO_VER_1 1
#define QRTR_PORT_CTRL UINT32_MAX
#define GLINK_CMD_RX_INTENT_REQ 7
#define GLINK_CMD_TX_DATA 9
#define ERESTARTSYS 512
#define ALIGN(x,a) (((x)+(a)-1)&~((a)-1))
#define cpu_to_le16(x) (x)
#define cpu_to_le32(x) (x)
#define READ_ONCE(x) (x)
#define WRITE_ONCE(x,v) ((x)=(v))
#define msecs_to_jiffies(x) ((unsigned long)(x))
#define time_before(a,b) ((long)((a)-(b))<0)
#define time_after(a,b) time_before(b,a)
#define time_after_eq(a,b) (!time_before(a,b))
#define EXPORT_SYMBOL_GPL(x)
#define pr_warn_ratelimited(...) ((void)0)
#define pr_info_once(...) ((void)0)
#define dev_warn_ratelimited(...) ((void)0)
#define trace_qcom_glink_cmd_rx_intent_req_tx(...) ((void)0)
#define trace_qcom_glink_cmd_tx_data_tx(...) ((void)0)
static unsigned long jiffies;
static int current;
static bool signalled;
#define signal_pending(x) (signalled || ((void)(x),false))
struct mutex {bool held;};
struct spin {bool held;};
static int mutex_trylock(struct mutex*m){if(m->held)return 0;m->held=true;return 1;}
static void mutex_lock(struct mutex*m){assert(mutex_trylock(m));}
static void mutex_unlock(struct mutex*m){assert(m->held);m->held=false;}
#define spin_lock(m) do{assert(!(m)->held);(m)->held=true;}while(0)
#define spin_unlock(m) do{assert((m)->held);(m)->held=false;}while(0)
#define spin_lock_irqsave(m,f) do{(f)=0;(void)(f);spin_lock(m);}while(0)
#define spin_unlock_irqrestore(m,f) do{(void)(f);spin_unlock(m);}while(0)

/* EXTRACT_CONSTANTS */
struct sock { bool sk_kern_sock; };
struct sk_buff;
struct qrtr_endpoint {int (*xmit)(struct qrtr_endpoint*,struct sk_buff*);};
struct sk_buff {struct sock*sk;size_t len;unsigned char raw[8192];size_t off;};
struct qrtr_node {bool legacy_flow;int (*bounded_xmit)(struct qrtr_endpoint*,struct sk_buff*,unsigned long);u32 nid;struct mutex ep_lock;struct qrtr_endpoint*ep;};
struct sockaddr_qrtr {u32 sq_node,sq_port;};
struct qrtr_hdr_v1 {u32 version,type,src_node_id,src_port_id,confirm_rx,size,dst_node_id,dst_port_id;};
struct qrtr_ctrl_pkt {u32 cmd,client_node,client_port,unused1,unused2;};
static int fake_flow_ret,flow_failed,normal_tx,bounded_tx,normal_rc,bounded_rc,freed;
static int qrtr_tx_wait(struct qrtr_node*n,int id,int p,int type,struct sock*s,unsigned int flags){return fake_flow_ret;}
static void qrtr_tx_flow_failed(struct qrtr_node*n,int id,int p){++flow_failed;}
static void kfree_skb(struct sk_buff*s){++freed;free(s);}
static void*skb_push(struct sk_buff*s,size_t z){assert(s->off>=z);s->off-=z;s->len+=z;return s->raw+s->off;}
static int skb_put_padto(struct sk_buff*s,unsigned int n){assert(n>=s->len&&n+s->off<=sizeof(s->raw));return 0;}
static int normal_cb(struct qrtr_endpoint*e,struct sk_buff*s){normal_tx++;kfree_skb(s);return normal_rc;}
static int bounded_cb(struct qrtr_endpoint*e,struct sk_buff*s,unsigned long deadline){assert(time_before(jiffies,deadline));bounded_tx++;kfree_skb(s);return bounded_rc;}
static struct mutex *release_mutex;
static unsigned long release_at;
static void schedule_timeout_interruptible(long n){assert(n==1);++jiffies;if(release_mutex&&jiffies==release_at)release_mutex->held=false;}
/* EXTRACT_QRTR */

struct glink_core_rx_intent {bool in_use;unsigned int id,size;};
struct idr {struct glink_core_rx_intent *entries[12];};
#define idr_for_each_entry(a,p,id) for(id=0;id<12;id++)if(((p)=(a)->entries[id]))
static void*idr_find(struct idr*a,unsigned int id){assert(id<12);return a->entries[id];}
struct qcom_glink_pipe {size_t length;};
struct qcom_glink {struct qcom_glink_pipe*tx_pipe;struct spin tx_lock;bool abort_tx,intentless,sent_read_notify;int tx_avail_notify;void*dev;const char*label;};
struct rpmsg_endpoint_ops {int x;};
static const struct rpmsg_endpoint_ops glink_endpoint_ops={0};
struct rpmsg_endpoint {const struct rpmsg_endpoint_ops*ops;};
struct glink_channel {struct rpmsg_endpoint ept;struct qcom_glink*glink;const char*name;struct spin intent_lock;struct idr riids;struct mutex intent_req_lock;int intent_req_result;bool intent_received;int intent_req_wq;unsigned int lcid,rcid;};
struct glink_msg_hdr {__le16 cmd,param1;__le32 param2;};
static struct glink_channel*to_glink_channel(struct rpmsg_endpoint*e){return (struct glink_channel*)e;}
static bool edge;
static bool qcom_glink_flame_slpi_edge(struct qcom_glink*g){return edge;}
static struct qcom_glink_pipe pipe0;
static struct qcom_glink gl;
static struct glink_channel ch;
static struct glink_core_rx_intent remote_intent;
static size_t avail;
static int data_commits,request_commits,notifies,kicks,request_kind;
static unsigned long set_avail_at,grant_at,abort_at,late_free_at;
static bool set_avail,grant_event,abort_event,late_free;
static size_t qcom_glink_tx_avail(struct qcom_glink*g){return avail;}
static void qcom_glink_send_read_notify(struct qcom_glink*g){assert(g->tx_lock.held);++notifies;}
static void qcom_glink_tx_write(struct qcom_glink*g,const void*h,size_t hz,const void*d,size_t dz){
 assert(g->tx_lock.held);assert(avail>=ALIGN(hz+dz,8));avail-=ALIGN(hz+dz,8);
 const struct glink_msg_hdr*m=h;
 if(m->cmd==GLINK_CMD_RX_INTENT_REQ){assert(hz==8&&dz==0);++request_commits;}
 else{assert(m->cmd==GLINK_CMD_TX_DATA&&hz==16&&dz>0);assert(ch.intent_lock.held);assert(ch.riids.entries[m->param2]&&ch.riids.entries[m->param2]->in_use);assert(((const uint32_t*)h)[3]==0);++data_commits;}
}
static void qcom_glink_tx_kick(struct qcom_glink*g){assert(g->tx_lock.held);++kicks;}
static void tick(void){
 ++jiffies;
 if(set_avail&&jiffies==set_avail_at){avail=4096;set_avail=false;}
 if(abort_event&&jiffies==abort_at){gl.abort_tx=true;abort_event=false;}
 if(grant_event&&request_commits&&jiffies==grant_at){
  ch.intent_req_result=request_kind!=2;
  if(request_kind!=2){ch.intent_received=true;if(request_kind==1)ch.riids.entries[1]=&remote_intent;}
  grant_event=false;
 }
 if(late_free&&jiffies==late_free_at){ch.riids.entries[1]=NULL;late_free=false;}
}
#define wait_event_timeout(w,condition,timeout) ({unsigned long rem=(timeout);(void)(w);assert(!gl.tx_lock.held&&!ch.intent_lock.held);while(!(condition)&&rem){tick();--rem;}(condition)?(rem?rem:1):0;})
/* EXTRACT_GLINK */
static void setup(void){
 memset(&gl,0,sizeof(gl));memset(&ch,0,sizeof(ch));pipe0.length=16384;gl.tx_pipe=&pipe0;gl.label="dsps";ch.glink=&gl;ch.name="IPCRTR";ch.ept.ops=&glink_endpoint_ops;
 edge=true;jiffies=100;avail=4096;data_commits=request_commits=notifies=kicks=0;set_avail=grant_event=abort_event=late_free=false;remote_intent=(struct glink_core_rx_intent){.id=1,.size=1100};
}
static struct sk_buff*skb(struct sock*sk,size_t n){struct sk_buff*b=calloc(1,sizeof(*b));assert(b);b->sk=sk;b->len=n;b->off=64;return b;}
static int qrtr_test(void){
 struct qrtr_endpoint e={.xmit=normal_cb};struct qrtr_node n={.legacy_flow=true,.bounded_xmit=bounded_cb,.nid=7,.ep=&e};
 struct sockaddr_qrtr from={1,100},to={7,25};struct sock user={0},kern={.sk_kern_sock=true};
 assert(qrtr_flame_bounded_tx(&n,&user,7,QRTR_TYPE_DATA,1008,MSG_DONTWAIT));
 assert(!qrtr_flame_bounded_tx(&n,&user,8,QRTR_TYPE_DATA,1008,MSG_DONTWAIT));
 assert(!qrtr_flame_bounded_tx(&n,&kern,7,QRTR_TYPE_DATA,1008,MSG_DONTWAIT));
 assert(!qrtr_flame_bounded_tx(&n,&user,7,QRTR_TYPE_DATA,1008,0));
 assert(!qrtr_flame_bounded_tx(&n,&user,7,QRTR_TYPE_DATA,4096,MSG_DONTWAIT));
 assert(!qrtr_flame_bounded_tx(&n,&user,7,QRTR_TYPE_RESUME_TX,20,MSG_DONTWAIT));
 assert(!qrtr_flame_bounded_tx(&n,NULL,7,QRTR_TYPE_RESUME_TX,20,0));
 fake_flow_ret=-EAGAIN;assert(qrtr_node_enqueue_flags(&n,skb(&user,1008),QRTR_TYPE_DATA,&from,&to,MSG_DONTWAIT)==-EAGAIN);assert(!bounded_tx&&!normal_tx);
 fake_flow_ret=0;bounded_rc=-EAGAIN;assert(qrtr_node_enqueue_flags(&n,skb(&user,1008),QRTR_TYPE_DATA,&from,&to,MSG_DONTWAIT)==-ENOBUFS);assert(bounded_tx==1);
 normal_rc=-EAGAIN;assert(qrtr_node_enqueue_flags(&n,skb(&user,4096),QRTR_TYPE_DATA,&from,&to,MSG_DONTWAIT)==-EAGAIN);assert(normal_tx==1);
 bounded_rc=0;normal_rc=0;assert(!qrtr_node_enqueue_flags(&n,skb(NULL,20),QRTR_TYPE_RESUME_TX,&from,&to,0));assert(bounded_tx==1&&normal_tx==2);
 normal_rc=-EAGAIN;assert(qrtr_node_enqueue_flags(&n,skb(&user,20),QRTR_TYPE_RESUME_TX,&from,&to,MSG_DONTWAIT)==-EAGAIN);assert(normal_tx==3);
 n.ep_lock.held=true;jiffies=100;fake_flow_ret=1;assert(qrtr_node_enqueue_flags(&n,skb(&user,1008),QRTR_TYPE_DATA,&from,&to,MSG_DONTWAIT)==-ETIMEDOUT);assert(jiffies==1600&&bounded_tx==1&&flow_failed==1&&n.ep_lock.held);
 release_mutex=&n.ep_lock;release_at=1605;assert(!qrtr_node_enqueue_flags(&n,skb(&user,1008),QRTR_TYPE_DATA,&from,&to,MSG_DONTWAIT));assert(jiffies==1605&&bounded_tx==2&&!n.ep_lock.held);release_mutex=NULL;
 assert(freed==7);return 0;
}
int main(void){
 assert(!qrtr_test());puts("PASS exact QRTR routing/true HIGH EAGAIN/transport errno/unmodified real RX credit/ep mutex deadline");
 char b[1008]={0};
 setup();ch.riids.entries[1]=&remote_intent;
 assert(!qcom_glink_flame_slpi_send(&ch.ept,b,sizeof(b),1600));assert(data_commits==1&&!request_commits&&remote_intent.in_use&&jiffies==100);
 setup();ch.riids.entries[1]=&remote_intent;avail=0;set_avail=true;set_avail_at=500;
 assert(!qcom_glink_flame_slpi_send(&ch.ept,b,sizeof(b),1600));assert(data_commits==1&&notifies==1&&jiffies==500&&remote_intent.in_use);
 setup();ch.riids.entries[1]=&remote_intent;avail=0;set_avail=true;set_avail_at=1600;
 assert(qcom_glink_flame_slpi_send(&ch.ept,b,sizeof(b),1600)==-ETIMEDOUT);assert(!data_commits&&!remote_intent.in_use&&jiffies==1600);
 setup();ch.riids.entries[1]=&remote_intent;avail=0;abort_event=true;abort_at=600;
 assert(qcom_glink_flame_slpi_send(&ch.ept,b,sizeof(b),1600)==-ECANCELED);assert(!data_commits&&!remote_intent.in_use&&jiffies==600);
 setup();avail=0;set_avail=true;set_avail_at=300;grant_event=true;grant_at=750;request_kind=1;
 assert(!qcom_glink_flame_slpi_send(&ch.ept,b,sizeof(b),1600));assert(request_commits==1&&data_commits==1&&jiffies==750&&remote_intent.in_use);
 setup();grant_event=true;grant_at=400;request_kind=2;
 assert(qcom_glink_flame_slpi_send(&ch.ept,b,sizeof(b),1600)==-ENOBUFS);assert(request_commits==1&&!data_commits);
 setup();grant_event=true;grant_at=400;request_kind=3;
 assert(qcom_glink_flame_slpi_send(&ch.ept,b,sizeof(b),1600)==-ENOBUFS);assert(request_commits==1&&!data_commits);
 setup();assert(qcom_glink_flame_slpi_send(&ch.ept,b,sizeof(b),1600)==-ETIMEDOUT);assert(request_commits==1&&!data_commits&&jiffies==1600);
 setup();ch.riids.entries[1]=&remote_intent;avail=0;late_free=true;late_free_at=300;set_avail=true;set_avail_at=400;
 assert(qcom_glink_flame_slpi_send(&ch.ept,b,sizeof(b),1600)==-ENOBUFS);assert(!data_commits);
 setup();edge=false;assert(qcom_glink_flame_slpi_send(&ch.ept,b,sizeof(b),1600)==-ENODEV&&!data_commits&&!request_commits);
 setup();assert(qcom_glink_flame_slpi_send(&ch.ept,b,2049,1600)==-EMSGSIZE&&!data_commits&&!request_commits);
 setup();pipe0.length=1024;assert(qcom_glink_flame_slpi_send(&ch.ept,b,sizeof(b),1600)==-EMSGSIZE&&!data_commits&&!request_commits);
 setup();ch.riids.entries[1]=&remote_intent;avail=0;jiffies=ULONG_MAX-200;set_avail=true;set_avail_at=100;
 assert(!qcom_glink_flame_slpi_send(&ch.ept,b,sizeof(b),300));assert(data_commits==1&&jiffies==100);
 puts("PASS exact GLINK one real request/commit, true intent ownership, FIFO delay/deadline, remote denied/missing intent, abort, no late/partial/oversize TX, wrap-safe time");return 0;
}
