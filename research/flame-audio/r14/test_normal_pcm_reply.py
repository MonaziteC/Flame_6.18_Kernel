#!/usr/bin/env python3
"""Host test exact protected RUN/WRITE reply implementation, no hardware."""
from pathlib import Path
import tempfile,subprocess,sys
p=Path(sys.argv[1])/'sound/soc/qcom/qdsp6/q6asm.c';s=p.read_text();start=s.index('static atomic64_t flame_asm_run_sequence');end=s.index('\n#endif\n\nstatic int32_t q6asm_stream_callback',start);production=s[start:end]
pre=r'''
#include <stdint.h>
#include <stdbool.h>
#include <stdio.h>
#include <assert.h>
#include <string.h>
#include <errno.h>
typedef uint32_t u32;typedef uint16_t u16;typedef int64_t s64;
typedef struct {s64 x;} atomic64_t;
#define ATOMIC64_INIT(x) {(x)}
static s64 atomic64_inc_return(atomic64_t *p){return ++p->x;}
#define BIT(x) (1U<<(x))
#define APR_BASIC_RSP_RESULT 0x110e8
#define APR_SVC_ASM 7
#define APR_DOMAIN_ADSP 4
#define APR_DOMAIN_APPS 5
#define APR_MSG_TYPE_EVENT 0
#define APR_MSG_TYPE_CMD_RSP 1
#define APR_PKT_VER 0
#define APR_HDR_SIZE 20
#define APR_HDR_FIELD_MT(h) (((h)>>8)&3)
#define APR_HDR_FIELD_VER(h) ((h)&15)
#define APR_HDR_FIELD_SIZE_BYTES(h) ((((h)>>4)&15)*4)
#define ASM_SESSION_CMD_RUN_V2 0x10daa
#define ASM_CLIENT_EVENT_CMD_RUN_DONE 1
#define ASM_CLIENT_EVENT_DATA_WRITE_DONE 2
#define SNDRV_PCM_STREAM_PLAYBACK 0
#define READ_ONCE(x) (x)
#define spin_lock_irqsave(l,f) ((void)(l),(f)=0)
#define spin_unlock_irqrestore(l,f) ((void)(l),(void)(f))
#define test_bit(n,p) (!!(*(p)&BIT(n)))
struct apr_hdr {u16 hdr_field,pkt_size;uint8_t src_svc,src_domain;u16 src_port;uint8_t dest_svc,dest_domain;u16 dest_port;u32 token,opcode;} __attribute__((packed));
struct apr_resp_pkt {struct apr_hdr hdr;void *payload;int payload_size;};
struct apr_pkt {struct apr_hdr hdr;};
struct aprv2_ibasic_rsp_result_t {u32 opcode,status;};
struct port{void*buf;u32 mem_map_handle;};
struct q6asm {bool disconnected;unsigned long quarantined;};
struct audio_client{int lock,session;void*adev;struct q6asm*q6asm;struct port port[2];u32 run_token;u16 run_port;bool run_pending,run_queued,run_terminal,run_live,run_failed;int run_result;u32 write_token,write_lsw,write_msw,write_handle;u16 write_port;bool write_pending,write_queued;};
static unsigned run_events,write_events;static struct audio_client *current;static int send_delta,early_status=-1;
static void q6asm_deliver_client_event(struct audio_client*ac,u32 event,u32 token,void *p){assert(ac==current);assert(token);(void)p;if(event==1)++run_events;else if(event==2)++write_events;else assert(0);}
static bool flame_asm_normal_run_reply(struct audio_client*,struct apr_resp_pkt*);
static struct apr_resp_pkt reply(u32 token,u32 opcode,u16 port,void*p,int n){return (struct apr_resp_pkt){.hdr={.hdr_field=0x50,.pkt_size=20+n,.src_svc=7,.dest_svc=7,.src_domain=4,.dest_domain=5,.src_port=port,.dest_port=port,.token=token,.opcode=opcode},.payload=p,.payload_size=n};}
static int apr_send_pkt(void *adev,struct apr_pkt*p){(void)adev;if(early_status>=0){struct aprv2_ibasic_rsp_result_t b={ASM_SESSION_CMD_RUN_V2,early_status};struct apr_resp_pkt r=reply(p->hdr.token,APR_BASIC_RSP_RESULT,p->hdr.src_port,&b,8);assert(flame_asm_normal_run_reply(current,&r));assert(!current->run_live);}return 32+send_delta;}
'''
post=r'''
static struct q6asm a;static struct audio_client ac;static struct apr_pkt p;static int tests;
static void reset(void){memset(&a,0,sizeof(a));memset(&ac,0,sizeof(ac));memset(&p,0,sizeof(p));current=&ac;ac.q6asm=&a;ac.port[0].buf=(void*)1;ac.port[0].mem_map_handle=22;ac.session=2;run_events=write_events=0;send_delta=0;early_status=-1;p.hdr.src_port=0x201;p.hdr.pkt_size=32;}
int main(void){
reset();assert(flame_asm_normal_run_send(&ac,&p)==0);assert(ac.run_pending&&!ac.run_live);struct aprv2_ibasic_rsp_result_t b={ASM_SESSION_CMD_RUN_V2,0};struct apr_resp_pkt r=reply(ac.run_token,APR_BASIC_RSP_RESULT,0x201,&b,8);assert(flame_asm_normal_run_reply(&ac,&r));assert(ac.run_live&&run_events==1);assert(flame_asm_normal_run_reply(&ac,&r));assert(run_events==1);++tests;
for(int i=0;i<8;i++){reset();assert(flame_asm_normal_run_send(&ac,&p)==0);b=(struct aprv2_ibasic_rsp_result_t){ASM_SESSION_CMD_RUN_V2,0};r=reply(ac.run_token,APR_BASIC_RSP_RESULT,0x201,&b,8);switch(i){case 0:r.hdr.token++;break;case 1:r.hdr.src_svc++;break;case 2:r.hdr.src_domain++;break;case 3:r.hdr.src_port++;break;case 4:r.hdr.hdr_field|=0x200;break;case 5:b.opcode++;break;case 6:b.status++;break;case 7:r.payload_size=7;break;}assert(flame_asm_normal_run_reply(&ac,&r));assert(!ac.run_live&&!run_events);++tests;}
for(int i=0;i<3;i++){reset();early_status=i==1?1:0;send_delta=i==2?-1:0;int ret=flame_asm_normal_run_send(&ac,&p);assert((i==0&&ret==0&&run_events==1&&ac.run_live)||(i!=0&&ret<0&&!run_events&&!ac.run_live));++tests;}
reset();assert(flame_asm_normal_run_send(&ac,&p)==0);flame_asm_normal_run_stop(&ac);b=(struct aprv2_ibasic_rsp_result_t){ASM_SESSION_CMD_RUN_V2,0};r=reply(ac.run_token,APR_BASIC_RSP_RESULT,0x201,&b,8);assert(flame_asm_normal_run_reply(&ac,&r));assert(!run_events&&!ac.run_live);++tests;
for(int i=0;i<12;i++){reset();ac.run_live=true;ac.write_pending=true;ac.write_queued=true;ac.write_token=BIT(28)|1;ac.write_port=0x201;ac.write_lsw=33;ac.write_msw=1;ac.write_handle=22;u32 body[4]={33,1,22,0};r=reply(ac.write_token,0x10d99,0x201,body,16);switch(i){case 1:r.hdr.token++;break;case 2:r.hdr.src_domain++;break;case 3:r.hdr.dest_port++;break;case 4:r.hdr.hdr_field|=0x200;break;case 5:body[0]++;break;case 6:body[1]++;break;case 7:body[2]++;break;case 8:body[3]++;break;case 9:r.payload_size--;break;case 10:ac.write_queued=false;break;case 11:flame_asm_normal_run_stop(&ac);break;}flame_asm_normal_write_reply(&ac,&r);assert(write_events==(i==0));flame_asm_normal_write_reply(&ac,&r);assert(write_events==(i==0));++tests;}
printf("PASS %d exact production protected RUN/WRITE validation scenarios (host mocks only)\n",tests);return 0;}
'''
with tempfile.TemporaryDirectory() as t:
 q=Path(t)/'test.c';q.write_text(pre+production+post);exe=Path(t)/'test';subprocess.run(['cc','-Wall','-Werror','-Wno-unused-variable','-fsanitize=undefined','-fno-sanitize-recover=all',str(q),'-o',str(exe)],check=True);subprocess.run([str(exe)],check=True)
