#!/usr/bin/env python3
"""Extract real R18 private AFE+ASM callbacks and test OEM frame variants.
Only fake hardware-neutral response metadata/body fixtures; no DSP is sent.
"""
from pathlib import Path
import subprocess,re,sys,tempfile
assert len(sys.argv)==2
source=Path(sys.argv[1]).resolve()/'sound/soc/qcom/qdsp6'
afe=(source/'q6afe.c').read_text()
asm=(source/'q6asm.c').read_text()
def f(t,n):
 m=re.search(r'(?m)^static\s+(?:bool|int|void)\s+'+n+r'\(',t)
 assert m,n
 start=m.start();b=t.find('{',start);depth=0
 for i in range(b,len(t)):
  if t[i]=='{':depth+=1
  elif t[i]=='}':
   depth-=1
   if depth==0:return t[start:i+1]
 raise ValueError(n)
functions=[(afe,n) for n in ('flame_afe_basic_reply_shape','flame_afe_get_temp_reply_shape',
                              'flame_afe_get_temp_reply','q6afe_callback')]
functions += [(asm,n) for n in ('flame_asm_reply_shape','flame_asm_response','flame_asm_normal_mem_reply',
                                'flame_run_peer','flame_asm_normal_run_reply','flame_asm_normal_write_reply')]
pre=r'''
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <stdbool.h>
#include <stdint.h>
#include <string.h>
#include <errno.h>
typedef uint8_t u8; typedef uint16_t u16; typedef uint32_t u32;
#define CONFIG_SND_SOC_QDSP6_FLAME_RESEARCH 1
#define APR_PKT_VER 0
#define APR_MSG_TYPE_EVENT 0
#define APR_MSG_TYPE_CMD_RSP 1
#define APR_MSG_TYPE_SEQ_CMD 2
#define APR_MSG_TYPE_NSEQ_CMD 3
#define APR_HDR_FIELD(msg_type,hdr_len,ver) (((msg_type&3)<<8)|((hdr_len&15)<<4)|(ver&15))
#define APR_HDR_FIELD_VER(h) (h&0x000f)
#define APR_HDR_FIELD_SIZE_BYTES(h) (((h&0x00f0)>>4)*4)
#define APR_HDR_FIELD_MT(h) ((h&0x0300)>>8)
#define APR_HDR_SIZE sizeof(struct apr_hdr)
#define APR_BASIC_RSP_RESULT 0x110e8u
#define AFE_PORT_CMD_GET_PARAM_V2 0x100f0u
#define AFE_PORT_CMDRSP_GET_PARAM_V2 0x10106u
#define AFE_CMD_REMOTE_LPASS_CORE_HW_VOTE_REQUEST 0x100f4u
#define AFE_CMD_RSP_REMOTE_LPASS_CORE_HW_VOTE_REQUEST 0x100f5u
#define ASM_CMDRSP_SHARED_MEM_MAP_REGIONS 0x10d93u
#define ASM_CMD_SHARED_MEM_MAP_REGIONS 0x10d92u
#define ASM_CMD_SHARED_MEM_UNMAP_REGIONS 0x10d94u
#define ASM_SESSION_CMD_RUN_V2 0x10daau
#define ASM_DATA_EVENT_WRITE_DONE_V2 0x10d99u
#define ASM_CLIENT_EVENT_CMD_RUN_DONE 0x1008u
#define ASM_CLIENT_EVENT_DATA_WRITE_DONE 0x1009u
#define APR_DOMAIN_ADSP 4
#define APR_DOMAIN_APPS 5
#define APR_SVC_AFE 4
#define APR_SVC_ASM 7
#define FLAME_CIRRUS_VI_V2_RESPONSE_BYTES 400u
#define MAX_SESSIONS 8
#define BIT(n) (1u<<(n))
#define READ_ONCE(x) (x)
#define spin_lock_irqsave(lock,flags) do{(void)(lock);flags=0;}while(0)
#define spin_unlock_irqrestore(lock,flags) ((void)(lock),(void)(flags))
#define complete(count) (*(count))++
#define dev_err(...) ((void)0)
#define kref_get_unless_zero(ref) ((*(ref)>0) ? ++*(ref) :0)
#define kref_put(ref,release) do { (void)(release); assert(*(ref)>1); --*(ref); }while(0)
#define q6asm_audio_client_release 0
struct apr_hdr {
 u16 hdr_field,pkt_size;u8 src_svc,src_domain;u16 src_port;u8 dest_svc,dest_domain;u16 dest_port;u32 token,opcode;
} __attribute__((packed));
_Static_assert(sizeof(struct apr_hdr)==20,"actual APR C header");
struct aprv2_ibasic_rsp_result_t {u32 opcode,status;};
struct apr_resp_pkt {struct apr_hdr hdr;void *payload;int payload_size;};
struct apr_device {void *dev;};
#define dev_get_drvdata(x) (*(x))
struct q6afe {
 int reply_lock,reply_done,reply_error;
 bool service_live,reply_pending,reply_strict,get_temp_pending,get_temp_received;
 u16 pending_src_port,pending_dst_port;
 u32 pending_token,pending_command,pending_response,reply_status,reply_handle;
 u8 get_temp_response[FLAME_CIRRUS_VI_V2_RESPONSE_BYTES];
};
struct audio_client;
struct q6asm {int slock;bool disconnected;struct audio_client *session[MAX_SESSIONS+1];};
struct audio_client {
 int lock,reply,error,refcount,run_result;
 void *dev;struct q6asm *q6asm;
 bool pending,normal_media,mem_mode,run_pending,run_terminal,run_queued,run_live,run_failed,write_pending,write_queued;
 u16 local,remote,run_port,write_port;
 u32 seq,opcode,mem_reply_opcode,mem_reply_handle,run_token,write_token,write_lsw,write_msw,write_handle;
};
static unsigned delivered,event_id;
static void q6asm_deliver_client_event(struct audio_client *ac,u32 event,u32 token,void *payload) {
 (void)ac;assert(token);(void)payload;delivered++;event_id=event;
}
static const void *memchr_inv(const void *p,int c,size_t n) {
 const u8 *s=p;for(size_t i=0;i<n;i++)if(s[i]!=(u8)c)return s+i;return NULL;
}
'''
post=r'''
static struct q6afe afe;
static struct apr_device adev={.dev=&afe};
static struct audio_client ac;
static struct q6asm asm_dev;
static struct apr_resp_pkt r;
static struct aprv2_ibasic_rsp_result_t basic;
static u32 body[4],handle;
static u8 report[412];
static unsigned tests;
static const u16 v0_event=APR_HDR_FIELD(0,5,0),v0_rsp=APR_HDR_FIELD(1,5,0),
                 oem_event=APR_HDR_FIELD(0,8,1),oem_rsp=APR_HDR_FIELD(1,8,1);
static void packet(u8 svc,u32 opcode,u32 token,u16 src,u16 dst,u16 hdr,void *ptr,int bytes) {
 r=(struct apr_resp_pkt){.hdr={.hdr_field=hdr,.pkt_size=APR_HDR_FIELD_SIZE_BYTES(hdr)+bytes,
    .src_svc=svc,.src_domain=APR_DOMAIN_ADSP,.src_port=src,
    .dest_svc=svc,.dest_domain=APR_DOMAIN_APPS,.dest_port=dst,.token=token,.opcode=opcode},
 .payload=ptr,.payload_size=bytes};
}
static void afe_basic(u16 hdr){
 afe=(struct q6afe){.service_live=true,.reply_pending=true,.reply_strict=true,
 .pending_src_port=12,.pending_dst_port=34,.pending_token=BIT(31)|7,
 .pending_command=0x100ef,.pending_response=0x100ef};
 basic=(struct aprv2_ibasic_rsp_result_t){.opcode=afe.pending_command};
 packet(APR_SVC_AFE,APR_BASIC_RSP_RESULT,afe.pending_token,34,12,hdr,&basic,8);
}
static void afe_get(u16 hdr,int bytes) {
 afe_basic(hdr); memset(report,0,sizeof(report)); for(int i=0;i<400;i++)report[i]=(u8)(31*i+7);
 afe.get_temp_pending=true;afe.pending_command=AFE_PORT_CMD_GET_PARAM_V2;
 afe.pending_response=AFE_PORT_CMDRSP_GET_PARAM_V2;afe.pending_dst_port=afe.pending_src_port=0;
 packet(APR_SVC_AFE,AFE_PORT_CMDRSP_GET_PARAM_V2,afe.pending_token,0,0,hdr,report,bytes);
}
static void asm_fixture(void) {
 memset(&asm_dev,0,sizeof(asm_dev));ac=(struct audio_client){.q6asm=&asm_dev,.refcount=1,.normal_media=true,
 .seq=BIT(31)|11,.local=0x101,.remote=0x101,.pending=true,.opcode=0x10db3};
 asm_dev.session[1]=&ac;delivered=event_id=0;
}
static void asm_basic(u16 hdr) {
 asm_fixture();basic=(struct aprv2_ibasic_rsp_result_t){.opcode=ac.opcode};
 packet(APR_SVC_ASM,APR_BASIC_RSP_RESULT,ac.seq,ac.remote,ac.local,hdr,&basic,8);
}
static void asm_mem(u16 hdr,bool map,bool dedicated) {
 asm_fixture();ac.seq=BIT(30)|12;ac.mem_mode=true;
 ac.opcode=map?ASM_CMD_SHARED_MEM_MAP_REGIONS:ASM_CMD_SHARED_MEM_UNMAP_REGIONS;
 ac.mem_reply_opcode=map?ASM_CMDRSP_SHARED_MEM_MAP_REGIONS:0;
 basic=(struct aprv2_ibasic_rsp_result_t){.opcode=ac.opcode};
 handle=0x55aa;
 packet(APR_SVC_ASM,dedicated?ASM_CMDRSP_SHARED_MEM_MAP_REGIONS:APR_BASIC_RSP_RESULT,
        ac.seq,0,0,hdr,dedicated?(void*)&handle:(void*)&basic,dedicated?4:8);
}
static void asm_run(u16 hdr,bool queued) {
 asm_fixture();ac.run_pending=true;ac.run_token=BIT(29)|13;ac.run_port=0x101;ac.run_queued=queued;
 basic=(struct aprv2_ibasic_rsp_result_t){.opcode=ASM_SESSION_CMD_RUN_V2};
 packet(APR_SVC_ASM,APR_BASIC_RSP_RESULT,ac.run_token,ac.run_port,ac.run_port,hdr,&basic,8);
}
static void asm_write(u16 hdr) {
 asm_fixture();ac.run_live=true;ac.write_pending=ac.write_queued=true;ac.write_token=77;ac.write_port=0x101;
 ac.write_lsw=0x12345000;ac.write_msw=1;ac.write_handle=0x1234;
 body[0]=ac.write_lsw;body[1]=ac.write_msw;body[2]=ac.write_handle;body[3]=0;
 packet(APR_SVC_ASM,ASM_DATA_EVENT_WRITE_DONE_V2,ac.write_token,ac.write_port,ac.write_port,hdr,body,16);
}
#define AC_BAD(mut) do{afe_basic(oem_rsp); mut; q6afe_callback(&adev,&r);assert(!afe.reply_pending&&afe.reply_done==1&&afe.reply_error==-EPROTO);tests++;}while(0)
#define AC_SKIP(mut) do{afe_basic(oem_rsp); mut; q6afe_callback(&adev,&r);assert(afe.reply_pending&&!afe.reply_done);tests++;}while(0)
#define GET_BAD(mut) do{afe_get(oem_rsp,412);mut;q6afe_callback(&adev,&r);assert(!afe.reply_pending&&afe.reply_done==1&&afe.reply_error==-EPROTO&&!afe.get_temp_received);tests++;}while(0)
#define GET_SKIP(mut) do{afe_get(oem_rsp,412);mut;q6afe_callback(&adev,&r);assert(afe.reply_pending&&!afe.reply_done&&!afe.get_temp_received);tests++;}while(0)
#define ASM_BAD(mut) do{asm_basic(oem_rsp);mut;flame_asm_response(&ac,&r);assert(!ac.pending&&ac.reply==1&&ac.error==-EPROTO);tests++;}while(0)
#define ASM_SKIP(mut) do{asm_basic(oem_rsp);mut;flame_asm_response(&ac,&r);assert(ac.pending&&!ac.reply);tests++;}while(0)
#define MEM_BAD(mut) do{asm_mem(oem_rsp,true,true);mut;assert(flame_asm_normal_mem_reply(&asm_dev,&r));assert(!ac.pending&&ac.reply==1&&ac.error==-EPROTO&&!ac.mem_reply_handle&&ac.refcount==1);tests++;}while(0)
#define RUN_BAD(mut) do{asm_run(oem_rsp,true);mut;assert(flame_asm_normal_run_reply(&ac,&r)&&ac.run_failed&&!ac.run_live&&!delivered);tests++;}while(0)
#define WRITE_BAD(mut) do{asm_write(oem_event);mut;flame_asm_normal_write_reply(&ac,&r);assert(!ac.write_pending&&ac.run_failed&&!ac.run_live&&!delivered);tests++;}while(0)
int main(void) {
 const u16 ok[]={v0_event,v0_rsp,oem_rsp};
 for(unsigned i=0;i<3;i++) {
  afe_basic(ok[i]);q6afe_callback(&adev,&r);assert(!afe.reply_pending&&afe.reply_done==1&&!afe.reply_error&&!afe.reply_status);tests++;
  asm_basic(ok[i]);flame_asm_response(&ac,&r);assert(!ac.pending&&ac.reply==1&&!ac.error);tests++;
  asm_mem(ok[i],true,true);assert(flame_asm_normal_mem_reply(&asm_dev,&r)&&!ac.pending&&!ac.error&&ac.mem_reply_handle==handle&&ac.refcount==1);tests++;
  asm_mem(ok[i],true,false);assert(flame_asm_normal_mem_reply(&asm_dev,&r)&&ac.pending&&!ac.reply&&!ac.mem_reply_handle&&ac.refcount==1);tests++;
  asm_mem(ok[i],false,false);assert(flame_asm_normal_mem_reply(&asm_dev,&r)&&!ac.pending&&!ac.error&&ac.reply==1);tests++;
  asm_run(ok[i],true);assert(flame_asm_normal_run_reply(&ac,&r)&&ac.run_live&&!ac.run_failed&&delivered==1&&event_id==ASM_CLIENT_EVENT_CMD_RUN_DONE);tests++;
 }
 AC_BAD(r.hdr.hdr_field=oem_event);AC_BAD(r.hdr.hdr_field=oem_rsp|0x400);AC_BAD(r.hdr.hdr_field=0x0171);AC_BAD(r.hdr.pkt_size--);AC_BAD(r.payload_size--);AC_BAD(r.payload_size++);AC_BAD(r.payload=NULL);
 AC_SKIP(r.hdr.token++);AC_SKIP(r.hdr.src_domain=3);AC_SKIP(r.hdr.dest_domain=4);AC_SKIP(r.hdr.src_svc=7);AC_SKIP(r.hdr.dest_svc=7);AC_SKIP(r.hdr.src_port++);AC_SKIP(r.hdr.dest_port++);AC_SKIP(r.hdr.hdr_field=0x0281);AC_SKIP(basic.opcode++);
 afe_basic(oem_rsp);basic.status=3;q6afe_callback(&adev,&r);assert(!afe.reply_pending&&afe.reply_status==3&&!afe.reply_error);tests++;
 afe_get(oem_rsp,412);basic.opcode=AFE_PORT_CMD_GET_PARAM_V2;packet(APR_SVC_AFE,APR_BASIC_RSP_RESULT,afe.pending_token,0,0,oem_rsp,&basic,8);q6afe_callback(&adev,&r);assert(afe.reply_pending&&!afe.get_temp_received);tests++;
 afe_get(oem_rsp,412);basic.opcode=AFE_PORT_CMD_GET_PARAM_V2;basic.status=2;packet(APR_SVC_AFE,APR_BASIC_RSP_RESULT,afe.pending_token,0,0,oem_rsp,&basic,8);q6afe_callback(&adev,&r);assert(!afe.reply_pending&&afe.reply_status==2&&!afe.get_temp_received);tests++;
 const u16 gethdr[]={v0_event,v0_rsp,oem_rsp};for(unsigned i=0;i<3;i++){
  afe_get(gethdr[i],i==2?412:400);q6afe_callback(&adev,&r);
  assert(!afe.reply_pending&&afe.reply_done==1&&!afe.reply_error&&afe.get_temp_received&&!memcmp(afe.get_temp_response,report,400));tests++;
 }
 for(int i=400;i<412;i++)GET_BAD(report[i]=1);
 GET_BAD(r.payload_size=400;r.hdr.pkt_size=432);GET_BAD(r.payload_size=411;r.hdr.pkt_size=443);
 GET_BAD(r.payload_size=413;r.hdr.pkt_size=445);GET_BAD(r.hdr.pkt_size--);GET_BAD(r.payload=NULL);
 GET_BAD(r.hdr.hdr_field=oem_event);GET_BAD(r.hdr.hdr_field|=0x400);GET_BAD(r.hdr.hdr_field=0x0171);
 GET_SKIP(r.hdr.token++);GET_SKIP(r.hdr.src_port=1);GET_SKIP(r.hdr.dest_port=1);GET_SKIP(r.hdr.src_svc=7);
 GET_SKIP(r.hdr.dest_svc=7);GET_SKIP(r.hdr.src_domain=3);GET_SKIP(r.hdr.dest_domain=4);GET_SKIP(r.hdr.hdr_field=0x0281);
 GET_SKIP(afe.get_temp_pending=false);GET_SKIP(afe.service_live=false);
 ASM_BAD(r.hdr.hdr_field=oem_event);ASM_BAD(r.hdr.hdr_field|=0x400);ASM_BAD(r.hdr.hdr_field=0x0171);ASM_BAD(r.hdr.pkt_size++);ASM_BAD(r.payload_size--);ASM_BAD(r.payload=NULL);
 ASM_SKIP(r.hdr.token++);ASM_SKIP(r.hdr.src_port++);ASM_SKIP(r.hdr.dest_port++);ASM_SKIP(r.hdr.src_svc=4);ASM_SKIP(r.hdr.dest_svc=4);ASM_SKIP(r.hdr.src_domain=3);ASM_SKIP(r.hdr.dest_domain=4);ASM_SKIP(basic.opcode++);ASM_SKIP(r.hdr.hdr_field=0x0281);
 asm_basic(oem_rsp);basic.status=3;flame_asm_response(&ac,&r);assert(!ac.pending&&ac.error==-EREMOTEIO);tests++;
 MEM_BAD(handle=0);MEM_BAD(r.hdr.hdr_field=oem_event);MEM_BAD(r.hdr.hdr_field|=0x400);MEM_BAD(r.hdr.pkt_size++);MEM_BAD(r.payload=NULL);MEM_BAD(r.payload_size=8);
 asm_mem(oem_rsp,true,true);r.hdr.token++;assert(flame_asm_normal_mem_reply(&asm_dev,&r)&&ac.pending&&!ac.reply&&ac.refcount==1);tests++;
 asm_mem(oem_rsp,true,true);r.hdr.src_port=1;assert(flame_asm_normal_mem_reply(&asm_dev,&r)&&ac.pending&&!ac.reply);tests++;
 asm_mem(oem_rsp,true,false);basic.status=3;assert(flame_asm_normal_mem_reply(&asm_dev,&r)&&!ac.pending&&ac.error==-EREMOTEIO);tests++;
 asm_run(oem_rsp,false);assert(flame_asm_normal_run_reply(&ac,&r)&&ac.run_terminal&&ac.run_pending&&!ac.run_live&&!delivered);tests++;
 asm_run(oem_rsp,true);asm_dev.disconnected=true;assert(flame_asm_normal_run_reply(&ac,&r)&&ac.run_failed&&!delivered);tests++;
 RUN_BAD(r.hdr.hdr_field=oem_event);RUN_BAD(r.hdr.pkt_size++);RUN_BAD(r.payload_size--);RUN_BAD(r.payload=NULL);RUN_BAD(basic.status=1);
 asm_run(oem_rsp,true);basic.opcode++;assert(flame_asm_normal_run_reply(&ac,&r)&&ac.run_pending&&!ac.run_terminal&&!delivered);tests++;
 asm_run(oem_rsp,true);r.hdr.token++;assert(flame_asm_normal_run_reply(&ac,&r)&&ac.run_pending&&!ac.run_terminal&&!delivered);tests++;
 const u16 writehdr[]={v0_event,v0_rsp,oem_event};
 for(unsigned i=0;i<3;i++){
  asm_write(writehdr[i]);flame_asm_normal_write_reply(&ac,&r);assert(ac.run_live&&!ac.run_failed&&!ac.write_pending&&delivered==1&&event_id==ASM_CLIENT_EVENT_DATA_WRITE_DONE);
  flame_asm_normal_write_reply(&ac,&r);assert(delivered==1);tests++;
 }
 WRITE_BAD(r.hdr.hdr_field=oem_rsp);WRITE_BAD(r.hdr.hdr_field|=0x400);WRITE_BAD(r.hdr.pkt_size++);WRITE_BAD(r.payload_size--);WRITE_BAD(r.payload=NULL);WRITE_BAD(ac.write_queued=false);
 for(int i=0;i<4;i++)WRITE_BAD(body[i]++);
 asm_write(oem_event);r.hdr.token++;flame_asm_normal_write_reply(&ac,&r);assert(ac.write_pending&&ac.run_live&&!delivered);tests++;
 asm_write(oem_event);r.hdr.src_port++;flame_asm_normal_write_reply(&ac,&r);assert(ac.write_pending&&ac.run_live&&!delivered);tests++;
 /* Exhaustively prove the exact new OEM header class; old v0 shape
  * checks remain unchanged and are counted separately. */
 for(unsigned h=0;h<=UINT16_MAX;h++) {
  bool old=APR_HDR_FIELD_VER(h)==0&&APR_HDR_FIELD_SIZE_BYTES(h)==20;
  afe_basic((u16)h);
  assert(flame_afe_basic_reply_shape(&r)==(old||h==oem_rsp));tests++;
  afe_get((u16)h,old?400:412);
  assert(flame_afe_get_temp_reply_shape(&r)==(old||h==oem_rsp));tests++;
  asm_basic((u16)h);assert(flame_asm_reply_shape(&r,8)==(old||h==oem_rsp));tests++;
  asm_mem((u16)h,true,true);assert(flame_asm_reply_shape(&r,4)==(old||h==oem_rsp));tests++;
  asm_write((u16)h);assert(flame_asm_reply_shape(&r,16)==(old||h==oem_event));tests++;
 }
 printf("AFE+ASM OEM receive PASS: %u extracted production cases, no remote\n",tests);
 return 0;
}
'''
with tempfile.TemporaryDirectory(prefix='flame-wire-test-') as td:
    p=Path(td)
    c=p/'test-oem-afe-asm.c'
    c.write_text(pre+'\n\n'.join(f(s,n) for s,n in functions)+post)
    exe=p/'test-oem-afe-asm'
    subprocess.run(['cc','-std=gnu11','-Wall','-Wextra','-Werror','-Wno-sign-compare',
     '-fsanitize=undefined','-fno-sanitize-recover=all',str(c),'-o',str(exe)],check=True)
    subprocess.run([str(exe)],check=True)
