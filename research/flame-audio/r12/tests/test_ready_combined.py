#!/usr/bin/env python3
"""Exercise actual R12 q6core callback/query functions, host test doubles only."""
from pathlib import Path as P
import argparse, subprocess, tempfile
parser=argparse.ArgumentParser(); parser.add_argument('source');args=parser.parse_args()
c=(P(args.source)/'sound/soc/qcom/qdsp6/q6core.c').read_text()
def take(a,b):
 i=c.index(a);return c[i:c.index(b,i)]
pre=r'''
#include <stdbool.h>
#include <stdint.h>
#include <stdlib.h>
#include <stdio.h>
#include <assert.h>
#include <stddef.h>
#include <string.h>
#include <errno.h>
#include <limits.h>
#define CONFIG_SND_SOC_QDSP6_FLAME_RESEARCH 1
#define ENOTSUPP 524
#define ADSP_EUNSUPPORTED 3
#define __packed __attribute__((packed))
#define GFP_ATOMIC 0
#define APR_MSG_TYPE_SEQ_CMD 2
#define APR_HDR_SIZE sizeof(struct apr_hdr)
#define APR_HDR_LEN(x) ((x)/4)
#define APR_PKT_VER 0
#define APR_HDR_FIELD(t,l,v) (((t)<<8)|((l)<<4)|(v))
#define APR_BASIC_RSP_RESULT 0x000110E8
#define APR_DOMAIN_ADSP 4
#define APR_DOMAIN_APPS 5
#define FLAME_AVCS_REGISTER_TOPOLOGIES 0x12923
#define complete(x) (++*(x))
#define APR_SVC_ADSP_CORE 3
#define BIT(x) (1u<<(x))
#define struct_size(p,m,n) (sizeof(*(p))+sizeof((p)->m[0])*(size_t)(n))
typedef uint32_t u32; typedef uint16_t u16; typedef int64_t s64;
struct mutex{bool held;};
static void mutex_lock(struct mutex*m){assert(!m->held);m->held=true;}
static void mutex_unlock(struct mutex*m){assert(m->held);m->held=false;}
#define lockdep_assert_held(m) assert((m)->held)
#define spin_lock_irqsave(m,f) do{(f)=0;mutex_lock(m);}while(0)
#define spin_unlock_irqrestore(m,f) do{(void)(f);mutex_unlock(m);}while(0)
#define READ_ONCE(x) (x)
#define WRITE_ONCE(x,v) ((x)=(v))
#define msecs_to_jiffies(ms) (ms)
#define dev_info(...) ((void)0)
static s64 flame_core_registration_sequence;
#define atomic64_inc_return(x) (++*(x))
struct waitq{int wakes;};
static void wake_up_all(struct waitq*w){w->wakes++;}
struct device {void *priv, *parent;};
struct apr_device{struct device dev;u16 domain_id,svc_id;struct {u16 id;void *pr;} svc;};
static void *dev_get_drvdata(struct device*d){return d->priv;}
struct apr_hdr {u16 hdr_field,pkt_size;uint8_t src_svc,src_domain;u16 src_port;uint8_t dest_svc,dest_domain;u16 dest_port;u32 token,opcode;} __packed;
struct apr_pkt {struct apr_hdr hdr;};
struct apr_resp_pkt {struct apr_hdr hdr;void *payload;size_t payload_size;};
struct aprv2_ibasic_rsp_result_t {u32 opcode,status;};
static void *kmemdup(const void *p,size_t z,int g){(void)g;void*v=malloc(z);assert(v);memcpy(v,p,z);return v;}
'''
pre+=take('#define ADSP_STATE_READY_TIMEOUT_MS','struct q6core {')
pre+=r'''
struct q6core {struct apr_device *adev;struct waitq wait;u32 avcs_state;struct mutex lock;bool resp_received,legacy_pending,legacy_faulted;u32 legacy_cmd,legacy_token;int legacy_error;struct avcs_cmdrsp_get_fwk_version *fwk_version;struct avcs_cmdrsp_get_version *svc_version;bool fwk_version_supported,get_state_supported,get_version_supported,is_version_requested;struct mutex topology_lock;bool topology_live,topology_pending;u32 topology_token,topology_cmd,topology_handle,topology_status;int topology_error;unsigned topology_done;};
static bool q6core_flame_topology_reply(struct q6core*,struct apr_resp_pkt*);
static int q6core_callback(struct apr_device*,struct apr_resp_pkt*);
enum {READY,NOT_READY,NO_RESPONSE,LOST,UNSUPPORTED,REMOTE_ERR,WRONG_TOKEN,ZERO_TOKEN,BASIC_ONLY,SHORT,LONG,STaleThenReady,SEND_FAIL,WRONG_OP,TOPO_TOKEN,LATE_NORMAL};
static int scenario, calls; static u32 last_token,late_token; static struct apr_device*pending;
static int apr_send_pkt(struct apr_device*d,struct apr_pkt*p){
 assert(p->hdr.pkt_size==20&&p->hdr.hdr_field==0x250&&p->hdr.opcode==AVCS_CMD_ADSP_EVENT_GET_STATE);
 assert(!p->hdr.src_port&&!p->hdr.dest_port);
 last_token=p->hdr.token; pending=d; calls++; return scenario==SEND_FAIL?-EBUSY:20;
}
static void reply(u32 op,u32 token,void *buf,size_t n){struct apr_resp_pkt p={.hdr={.opcode=op,.token=token,.src_svc=3,.src_domain=4,.dest_svc=3,.dest_domain=5},.payload=buf,.payload_size=n};q6core_callback(pending,&p);}
static void deliver(void){
 u32 state[2]={1,4};struct aprv2_ibasic_rsp_result_t basic={AVCS_CMD_ADSP_EVENT_GET_STATE,0};struct q6core *c=pending->dev.priv;
 switch(scenario){
 case NO_RESPONSE:case SEND_FAIL:return;
 case LOST:c->topology_live=false;c->legacy_pending=false;return;
 case UNSUPPORTED:basic.status=ADSP_EUNSUPPORTED;reply(APR_BASIC_RSP_RESULT,last_token,&basic,sizeof basic);return;
 case REMOTE_ERR:basic.status=7;reply(APR_BASIC_RSP_RESULT,last_token,&basic,sizeof basic);return;
 case WRONG_TOKEN:reply(AVCS_CMDRSP_ADSP_EVENT_GET_STATE,last_token+1,state,4);return;
 case ZERO_TOKEN:reply(AVCS_CMDRSP_ADSP_EVENT_GET_STATE,0,state,4);return;
 case BASIC_ONLY:reply(APR_BASIC_RSP_RESULT,last_token,&basic,sizeof basic);return;
 case SHORT:reply(AVCS_CMDRSP_ADSP_EVENT_GET_STATE,last_token,state,3);return;
 case LONG:reply(AVCS_CMDRSP_ADSP_EVENT_GET_STATE,last_token,state,8);return;
 case WRONG_OP:reply(AVCS_GET_VERSIONS_RSP,last_token,state,4);return;
 case TOPO_TOKEN:reply(AVCS_CMDRSP_ADSP_EVENT_GET_STATE,BIT(31)|1,state,4);return;
 case STaleThenReady:reply(AVCS_CMDRSP_ADSP_EVENT_GET_STATE,last_token-1,state,4);assert(c->legacy_pending&&!c->resp_received);break;
 case LATE_NORMAL:reply(AVCS_CMDRSP_ADSP_EVENT_GET_STATE,late_token,state,4);assert(c->legacy_pending&&!c->resp_received);break;
 default:break;
 }
 if(scenario==NOT_READY)state[0]=0;
 reply(AVCS_CMDRSP_ADSP_EVENT_GET_STATE,last_token,state,4);
}
#define wait_event_timeout(w,condition,t) ({(void)(w);(void)(t);if(!(condition))deliver();(condition)?1L:0L;})
'''
pre+=take('#define FL_MAP ','#endif /* CONFIG_SND_SOC_QDSP6_FLAME_RESEARCH */')
pre+=take('static int q6core_callback(','static int q6core_get_fwk_versions')
pre+=take('static bool q6core_flame_is_service(','static bool q6core_flame_same_router(')
post=r'''
static void init(struct q6core*c,struct apr_device*d){memset(c,0,sizeof(*c));memset(d,0,sizeof(*d));d->dev.priv=c;d->dev.parent=d;d->svc.pr=d;d->domain_id=4;d->svc_id=d->svc.id=3;c->adev=d;c->topology_live=true;calls=0;}
int main(void){struct q6core c;struct apr_device d;const int expect[]={0,-EAGAIN,-ETIMEDOUT,-ENODEV,-ENOTSUPP,-EREMOTEIO,-ETIMEDOUT,-ETIMEDOUT,-ETIMEDOUT,-EPROTO,-EPROTO,0,-EBUSY,-ETIMEDOUT,-ETIMEDOUT};u32 prior=0;
 for(scenario=READY;scenario<=TOPO_TOKEN;scenario++){
   init(&c,&d);c.avcs_state=0xfeed;c.get_state_supported=true; int rc=q6core_flame_require_adsp_ready(&c);
   assert(rc==expect[scenario] && calls==1 && !c.legacy_faulted && !c.legacy_token && !c.legacy_pending && !c.lock.held && !c.topology_lock.held);
   assert((last_token & (BIT(30)|BIT(31)))==BIT(30)&&last_token!=prior);prior=last_token;
   if(!rc)assert(c.avcs_state==1);printf("case %d -> %d: one GET_STATE only PASS\n",scenario,rc);
 }
 init(&c,&d);scenario=NO_RESPONSE;assert(q6core_flame_require_adsp_ready(&c)==-ETIMEDOUT);late_token=last_token;scenario=LATE_NORMAL;mutex_lock(&c.lock);assert(q6core_legacy_query(&c,AVCS_CMD_ADSP_EVENT_GET_STATE)==0);mutex_unlock(&c.lock);assert(calls==2&&last_token==0&&c.avcs_state==1);puts("late unique response ignored by zero-token legacy path, then real matching response accepted");
 init(&c,&d);c.topology_live=false;assert(q6core_flame_require_adsp_ready(&c)==-ENODEV&&!calls);init(&c,&d);d.svc_id=1;assert(q6core_flame_require_adsp_ready(&c)==-ENODEV&&!calls);puts("invalid service and dead binding fail before transport");
 init(&c,&d);flame_core_registration_sequence=BIT(30)-1;assert(q6core_flame_require_adsp_ready(&c)==-EOVERFLOW&&!calls);puts("token overflow fails before transport");
 puts("PASS 18 combined actual callback/readiness cases; no hardware, no REGISTER/MAP/UNMAP, no playback or calibration");return 0;}
'''
with tempfile.TemporaryDirectory(prefix="flame-ready-") as t:
 f=P(t)/'ready.c';f.write_text(pre+post)
 subprocess.run(['cc','-std=gnu11','-Wall','-Werror','-Wno-misleading-indentation','-fsanitize=undefined','-fno-sanitize-recover=all',str(f),'-o',t+'/ready'],check=True)
 subprocess.run([t+'/ready'],check=True)
