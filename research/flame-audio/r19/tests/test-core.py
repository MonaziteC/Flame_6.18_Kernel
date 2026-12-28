#!/usr/bin/env python3
"""Execute exact R14 production protocol state model without hardware/transport."""
from pathlib import Path
import subprocess,sys,tempfile
assert len(sys.argv)==2
p=Path(sys.argv[1])/'sound/soc/qcom/qdsp6'
h='\n'.join(x for x in (p/'flame-avcs-v3-transaction.h').read_text().splitlines() if not x.startswith('#include'))
c='\n'.join(x for x in (p/'flame-avcs-v3-transaction.c').read_text().splitlines() if not x.startswith('#include'))
assert 'apr_send_pkt(' not in c and 'dma_buf_attach(' not in c
pre=r'''
#include <stdint.h>
#include <stdbool.h>
#include <stddef.h>
#include <assert.h>
#include <errno.h>
#include <stdio.h>
#include <string.h>
typedef uint8_t u8; typedef uint16_t u16; typedef uint32_t u32; typedef uint64_t u64; typedef int64_t s64;
typedef struct {s64 x;} atomic64_t;
#define ATOMIC64_INIT(x) {(x)}
static s64 atomic64_read(atomic64_t*a){return a->x;}
static s64 atomic64_cmpxchg(atomic64_t*a,s64 old,s64 new){s64 before=a->x;if(before==old)a->x=new;return before;}
struct kernel_param {int x;};
struct kernel_param_ops { int (*get)(char *,const struct kernel_param *); };
#define module_param_cb(n,ops,p,perm) static const struct kernel_param_ops *n __attribute__((used))=ops
#define APR_DOMAIN_APPS 5
#define APR_DOMAIN_ADSP 4
#define APR_SVC_ADSP_CORE 3
#define APR_BASIC_RSP_RESULT 0x110e8
#define APR_RSP_ACCEPTED 0x100be
#define APR_MSG_TYPE_EVENT 0
#define APR_MSG_TYPE_CMD_RSP 1
#define APR_MSG_TYPE_SEQ_CMD 2
#define APR_MSG_TYPE_NSEQ_CMD 3
#define APR_PKT_VER 0
#define APR_HDR_FIELD_MT(h) (((h)&0x0300)>>8)
#define APR_HDR_FIELD_VER(h) ((h)&0x000f)
#define APR_HDR_FIELD_SIZE_BYTES(h) ((((h)&0xf0)>>4)*4)
struct apr_hdr {u16 hdr_field,pkt_size;u8 src_svc,src_domain;u16 src_port;u8 dest_svc,dest_domain;u16 dest_port;u32 token,opcode;} __attribute__((packed));
struct apr_resp_pkt {struct apr_hdr hdr;void *payload;int payload_size;};
struct apr_device{int x;};struct q6core{int x;};
static u32 get_unaligned_le32(const void*v){const u8*p=v;return (u32)p[0]|(u32)p[1]<<8|(u32)p[2]<<16|(u32)p[3]<<24;}
'''
post=r'''
static struct q6core core, core2;
static struct apr_device afe, afe2;
static int source, dma, other;
static const struct flame_avcs_v3_identity factory={&core,&afe,&source,&dma,7,8,9,FL_V3_AUTH_FACTORY};
static const struct flame_avcs_v3_identity hal={&core,&afe,&source,&dma,7,8,9,FL_V3_AUTH_HAL_TYPE39};
static unsigned cases;
static struct apr_resp_pkt response(u32 tok,u32 opcode,void *p,int n,bool event){
 return (struct apr_resp_pkt) {.hdr={.hdr_field=event?0x0050:0x0150,.pkt_size=20+n,.src_svc=3,.src_domain=4,.dest_svc=3,.dest_domain=5,.token=tok,.opcode=opcode},.payload=p,.payload_size=n};
}
static void phase(struct flame_avcs_v3_txn*t,const struct flame_avcs_v3_identity*id,enum flame_avcs_v3_step s,bool early,bool oem){
 u32 tok=0,p[2]={0};int n;u32 opcode;
 assert(flame_avcs_v3_txn_arm(t,id,s,&tok)==0&&tok==t->token[s]&&(tok&0xc0000000u)==0x80000000u);
 if(s==FL_V3_MAP){p[0]=0xaaaa;opcode=FL_V3_MAP_REPLY;n=4;}else{p[0]=s==FL_V3_REGISTER?FL_V3_REGISTER_OPCODE:FL_V3_UNMAP_OPCODE;opcode=APR_BASIC_RSP_RESULT;n=8;}
 struct apr_resp_pkt r=response(tok,opcode,p,n,s==FL_V3_MAP);
 if(oem){r.hdr.hdr_field=0x0181;r.hdr.pkt_size=32+n;}
 if(early){assert(flame_avcs_v3_txn_reply(t,id,&r)==0);assert(flame_avcs_v3_txn_tx_result(t,id,s,s==FL_V3_MAP?40:s==FL_V3_REGISTER?36:24)==1);}
 else {assert(flame_avcs_v3_txn_tx_result(t,id,s,s==FL_V3_MAP?40:s==FL_V3_REGISTER?36:24)==0);assert(flame_avcs_v3_txn_reply(t,id,&r)==1);}
 assert(flame_avcs_v3_txn_reply(t,id,&r)==0);cases++;
}
static void full(const struct flame_avcs_v3_identity*id,unsigned ordering,bool oem){
 struct flame_avcs_v3_txn t={0};struct flame_avcs_v3_ack ack,bad;assert(flame_avcs_v3_txn_begin(&t,id)==0);
 assert(flame_avcs_v3_txn_ticket(&t,id,&ack)<0);
 for(int i=0;i<3;i++){phase(&t,id,i,(ordering>>i)&1,oem);assert(flame_avcs_v3_txn_ticket(&t,id,&ack)<0);}
 assert(t.stage==FL_V3_REMOTE_RELEASED&&!t.handle);
 assert(flame_avcs_v3_txn_local_released(&t,id,0)==0);assert(flame_avcs_v3_txn_ticket(&t,id,&ack)==0);
 assert(ack.variant==1&&ack.bytes==4060&&ack.coverage==15&&ack.id.authority==id->authority);
 assert(flame_avcs_v3_txn_ticket_check(&t,id,&ack)==0);bad=ack;bad.id.authority=id->authority==FL_V3_AUTH_FACTORY?FL_V3_AUTH_HAL_TYPE39:FL_V3_AUTH_FACTORY;assert(flame_avcs_v3_txn_ticket_check(&t,id,&bad)<0);
 for(int i=0;i<3;i++){bad=ack;if(i==0)bad.map_token++;if(i==1)bad.register_token++;if(i==2)bad.unmap_token++;assert(flame_avcs_v3_txn_ticket_check(&t,id,&bad)<0);}
 bad=ack;bad.coverage=0xb;assert(flame_avcs_v3_txn_ticket_check(&t,id,&bad)<0);
 assert(flame_avcs_v3_txn_begin(&t,id)==-EBUSY);flame_avcs_v3_txn_lost(&t,-ENODEV);assert(t.stage==FL_V3_INVALIDATED&&flame_avcs_v3_txn_ticket_check(&t,id,&ack)<0);cases++;
}
static void bad_reply(unsigned mode){
 struct flame_avcs_v3_txn t={0};u32 tok,p[2]={0x123,0};assert(flame_avcs_v3_txn_begin(&t,&factory)==0);assert(flame_avcs_v3_txn_arm(&t,&factory,0,&tok)==0);assert(flame_avcs_v3_txn_tx_result(&t,&factory,0,40)==0);
 struct apr_resp_pkt r=response(tok,FL_V3_MAP_REPLY,p,4,false);
 switch(mode){
 case 0:r.hdr.token++;break;case 1:r.hdr.src_svc++;break;case 2:r.hdr.dest_svc++;break;case 3:r.hdr.src_domain++;break;case 4:r.hdr.dest_domain++;break;case 5:r.hdr.src_port++;break;case 6:r.hdr.dest_port++;break;case 7:r.hdr.hdr_field=0x0250;break;case 8:r.hdr.hdr_field=0x0350;break;case 9:r.hdr.opcode=APR_RSP_ACCEPTED;break;case 10:r.hdr.opcode=APR_BASIC_RSP_RESULT;r.hdr.pkt_size=28;r.payload_size=8;p[0]=FL_V3_MAP_OPCODE;p[1]=0;break;case 11:r.payload=NULL;break;case 12:r.payload_size=3;r.hdr.pkt_size=23;break;case 13:r.hdr.pkt_size=25;break;case 14:r.hdr.hdr_field=0x0060;break;case 15:p[0]=0;break;case 16:r.hdr.opcode=APR_BASIC_RSP_RESULT;r.hdr.pkt_size=28;r.payload_size=8;p[0]=FL_V3_MAP_OPCODE;p[1]=1;break;
 }
 int ret=flame_avcs_v3_txn_reply(&t,&factory,&r);
 if(mode<=10){assert(ret==0&&t.stage==FL_V3_MAP_PENDING);flame_avcs_v3_txn_lost(&t,-ETIMEDOUT);}else assert(ret<0);
 assert(t.stage==FL_V3_UNKNOWN);assert(flame_avcs_v3_txn_cancel_before_map(&t,&factory)<0);cases++;
}
static void bad_oem(unsigned mode){
 struct flame_avcs_v3_txn t={0};u32 tok,p[2]={0x123,0};assert(flame_avcs_v3_txn_begin(&t,&factory)==0);assert(flame_avcs_v3_txn_arm(&t,&factory,0,&tok)==0);assert(flame_avcs_v3_txn_tx_result(&t,&factory,0,40)==0);
 struct apr_resp_pkt r=response(tok,FL_V3_MAP_REPLY,p,4,false);r.hdr.hdr_field=0x0181;r.hdr.pkt_size=36;
 switch(mode){
 case 0:r.hdr.token++;break;case 1:r.hdr.src_svc++;break;case 2:r.hdr.dest_svc++;break;case 3:r.hdr.src_domain++;break;case 4:r.hdr.dest_domain++;break;case 5:r.hdr.src_port++;break;case 6:r.hdr.dest_port++;break;case 7:r.hdr.hdr_field=0x0281;break;case 8:r.hdr.hdr_field=0x0381;break;case 9:r.hdr.opcode=APR_RSP_ACCEPTED;break;case 10:r.hdr.opcode=APR_BASIC_RSP_RESULT;r.hdr.pkt_size=40;r.payload_size=8;p[0]=FL_V3_MAP_OPCODE;p[1]=0;break;case 11:r.payload=NULL;break;case 12:r.payload_size=3;r.hdr.pkt_size=35;break;case 13:r.hdr.pkt_size=37;break;case 14:r.hdr.hdr_field=0x0161;break;case 15:p[0]=0;break;case 16:r.hdr.opcode=APR_BASIC_RSP_RESULT;r.hdr.pkt_size=40;r.payload_size=8;p[0]=FL_V3_MAP_OPCODE;p[1]=1;break;case 17:r.hdr.hdr_field=0x0180;break;case 18:r.hdr.hdr_field=0x0182;break;case 19:r.hdr.hdr_field=0x0081;break;case 20:r.hdr.hdr_field=0x1181;break;case 21:r.hdr.hdr_field=0x0171;break;case 22:r.hdr.hdr_field=0x0191;break;case 23:r.payload_size=8;r.hdr.pkt_size=40;break;case 24:r.hdr.opcode=APR_BASIC_RSP_RESULT;r.hdr.pkt_size=36;r.payload_size=4;break;case 25:r.hdr.opcode=APR_BASIC_RSP_RESULT;r.hdr.pkt_size=40;r.payload_size=8;p[0]=FL_V3_UNMAP_OPCODE;p[1]=0;break;
 }
 int ret=flame_avcs_v3_txn_reply(&t,&factory,&r);
 if(mode<=10||mode==25){assert(ret==0&&t.stage==FL_V3_MAP_PENDING);flame_avcs_v3_txn_lost(&t,-ETIMEDOUT);}else assert(ret<0);
 assert(t.stage==FL_V3_UNKNOWN);assert(flame_avcs_v3_txn_cancel_before_map(&t,&factory)<0);cases++;
}
static void other_failures(void){
 struct flame_avcs_v3_txn t={0};u32 tok,p=123;struct apr_resp_pkt r;
 assert(flame_avcs_v3_txn_begin(&t,&factory)==0);assert(flame_avcs_v3_txn_cancel_before_map(&t,&factory)==0);assert(t.stage==FL_V3_NO_REMOTE_CANCELLED);assert(flame_avcs_v3_txn_arm(&t,&factory,0,&tok)<0);cases++;
 for(int v=0;v<4;v++) {memset(&t,0,sizeof t);assert(flame_avcs_v3_txn_begin(&t,&factory)==0);assert(flame_avcs_v3_txn_arm(&t,&factory,0,&tok)==0);r=response(tok,FL_V3_MAP_REPLY,&p,4,false);assert(flame_avcs_v3_txn_reply(&t,&factory,&r)==0);int sent[]={0,39,41,-EIO};assert(flame_avcs_v3_txn_tx_result(&t,&factory,0,sent[v])<0&&t.stage==FL_V3_UNKNOWN);cases++;}
 for(int mode=0;mode<3;mode++){memset(&t,0,sizeof t);assert(flame_avcs_v3_txn_begin(&t,&factory)==0);for(int i=0;i<mode;i++)phase(&t,&factory,i,false,true);assert(flame_avcs_v3_txn_arm(&t,&factory,mode,&tok)==0);flame_avcs_v3_txn_lost(&t,-ENODEV);assert(t.stage==FL_V3_UNKNOWN);cases++;}
 memset(&t,0,sizeof t);assert(flame_avcs_v3_txn_begin(&t,&factory)==0);for(int i=0;i<3;i++)phase(&t,&factory,i,false,true);assert(flame_avcs_v3_txn_local_released(&t,&factory,-ESTALE)<0&&t.stage==FL_V3_UNKNOWN);cases++;
 for(int i=0;i<8;i++){struct flame_avcs_v3_identity bad=factory;memset(&t,0,sizeof t);assert(flame_avcs_v3_txn_begin(&t,&factory)==0);assert(flame_avcs_v3_txn_arm(&t,&factory,0,&tok)==0);switch(i){case 0:bad.core=&core2;break;case 1:bad.afe=&afe2;break;case 2:bad.source_owner=&other;break;case 3:bad.dma_owner=&other;break;case 4:bad.owner_epoch++;break;case 5:bad.binding_epoch++;break;case 6:bad.dsp_generation++;break;case 7:bad.authority=FL_V3_AUTH_HAL_TYPE39;break;}assert(flame_avcs_v3_txn_tx_result(&t,&bad,0,40)<0&&t.stage==FL_V3_UNKNOWN);cases++;}
 memset(&t,0,sizeof t);fl_v3_sequence.x=FL_V3_TOKEN_MAX-2;assert(flame_avcs_v3_txn_begin(&t,&factory)==-EOVERFLOW&&t.stage==FL_V3_EMPTY);cases++;
}
int main(void){for(unsigned i=0;i<8;i++){full(&factory,i,false);full(&hal,i,false);full(&factory,i,true);full(&hal,i,true);}for(unsigned i=0;i<17;i++)bad_reply(i);for(unsigned i=0;i<26;i++)bad_oem(i);other_failures();printf("PASS %u actual V3 peer/token/queued+terminal/authority/unknown state cases; no device, DMA or transport.\\n",cases);}
'''
with tempfile.TemporaryDirectory(prefix='flame-v3-txn-test-') as td:
 f=Path(td)/'test.c'; f.write_text(pre+'\n'+h+'\n'+c+'\n'+post);o=Path(td)/'test';subprocess.run(['cc','-Wall','-Werror','-fsanitize=undefined','-fno-sanitize-recover=all',str(f),'-o',str(o)],check=True);subprocess.run([str(o)],check=True)
