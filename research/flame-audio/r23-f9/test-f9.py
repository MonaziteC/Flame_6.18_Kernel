#!/usr/bin/env python3
"""Run the changed F9 send helper and ASM callback against mock transport."""
import sys,tempfile,subprocess
from pathlib import Path
q=Path(sys.argv[1])/'sound/soc/qcom/qdsp6'
s=(q/'q6asm.c').read_text()
def func(t,name):
 i=t.index(name)
 return t[i:t.index('\n}',i)+2]
code=r'''
#include <assert.h>
#include <errno.h>
#include <stdint.h>
#include <stdbool.h>
#include <string.h>
typedef uint16_t u16;
typedef uint32_t u32;
struct apr_device {int i;};
struct apr_pkt {int i;};
static bool gone,remove_on_sleep;
static int calls,sleeps,busy,result;
#define READ_ONCE(x) (x)
static int apr_send_pkt(struct apr_device *d,struct apr_pkt *p){return ++calls<=busy?-EBUSY:result;}
static void usleep_range(int lo,int hi){assert(lo==500&&hi==1000);sleeps++;gone=remove_on_sleep;}
#define APR_HDR_FIELD(m,l,v) (((m)<<8)|((l)<<4)|(v))
#define APR_HDR_FIELD_VER(h) ((h)&15)
#define APR_HDR_FIELD_SIZE_BYTES(h) (((h)&240)>>2)
#define APR_HDR_FIELD_MT(h) (((h)>>8)&3)
#define APR_HDR_SIZE 20
#define APR_PKT_VER 0
#define APR_BASIC_RSP_RESULT 0x110e8
#define ASM_CMDRSP_SHARED_MEM_MAP_REGIONS 0x10D93
#define ASM_DATA_EVENT_WRITE_DONE_V2 0x10D99
#define APR_MSG_TYPE_CMD_RSP 1
#define APR_MSG_TYPE_EVENT 0
#define APR_SVC_ASM 7
#define APR_DOMAIN_ADSP 4
#define APR_DOMAIN_APPS 5
#define BIT(n) (1U<<(n))
#define MAX_SESSIONS 2
#define spin_lock_irqsave(a,b) ((void)0)
#define spin_unlock_irqrestore(a,b) ((void)0)
#define kref_get_unless_zero(a) true
#define kref_put(a,b) ((void)0)
#define complete(a) (++completed)
static int completed;
struct apr_hdr {u16 hdr_field,pkt_size,src_svc,dest_svc,src_domain,dest_domain,src_port,dest_port;u32 token,opcode;};
struct apr_resp_pkt {struct apr_hdr hdr;int payload_size;void *payload;};
struct aprv2_ibasic_rsp_result_t {u32 opcode,status;};
struct audio_client {bool normal_media,pending,mem_mode;u32 seq,mem_reply_opcode,mem_reply_handle,opcode;int error;};
struct q6asm {struct audio_client *session[3];};
'''
code+=func((q/'flame-small-apr.h').read_text(),'static inline int flame_apr_send_small')+'\n'
code+=func(s,'static bool flame_asm_reply_shape(')+'\n'+func(s,'static bool flame_asm_normal_mem_reply(')
code+=r'''
int main(void){
 int errs[]={40,1,0,-EAGAIN,-ETIMEDOUT,-EIO,-ENODEV};
 for(int i=0;i<7;i++)for(busy=0;busy<=9;busy++){
  calls=sleeps=0;result=errs[i];
  assert(flame_apr_send_small(NULL,NULL,&gone)==(busy>8?-EBUSY:result));
  assert(calls==(busy>8?9:busy+1)&&sleeps==calls-1);
 }
 calls=sleeps=0;remove_on_sleep=true;
 assert(flame_apr_send_small(NULL,NULL,&gone)==-ENODEV&&calls==1);
 assert(flame_apr_send_small(NULL,NULL,&gone)==-ENODEV&&calls==1);
 for(int i=0;i<17;i++){
  u32 data[]={123,0};
  struct audio_client ac={true,true,true,BIT(30)|1,0x10d93,0,123,-ETIMEDOUT};
  struct q6asm a={{NULL,&ac,NULL}};
  struct apr_resp_pkt r={{0x81,36,7,7,4,5,0,0,ac.seq,0x10d93},4,data};
  completed=0;
  switch(i){
   case 1:r.hdr.hdr_field=0x181;break;
   case 2:r.hdr.hdr_field=0x150;r.hdr.pkt_size=24;break;
   case 3:data[0]=0;break;
   case 4:r.hdr.pkt_size++;break;
   case 5:r.payload=NULL;break;
   case 6:r.payload_size=8;break;
   case 7:r.hdr.hdr_field=0x82;break;
   case 8:r.hdr.token++;break;
   case 9:r.hdr.src_port++;break;
   case 10:r.hdr.dest_svc++;break;
   case 11:r.hdr.src_domain++;break;
   case 12:ac.pending=false;break;
   case 13:r.hdr.opcode++;break;
   case 14:r.hdr.hdr_field=0x281;break;
   case 15:case 16:r.hdr.opcode=APR_BASIC_RSP_RESULT;r.hdr.pkt_size=40;r.payload_size=8;
    if(i==15)r.hdr.hdr_field=0x181;break;
  }
  assert(flame_asm_normal_mem_reply(&a,&r));
  if(i<3)assert(completed==1&&ac.error==0&&ac.mem_reply_handle==123);
  else if(i<8||i==16)assert(completed==1&&ac.error==-EPROTO&&!ac.mem_reply_handle);
  else assert(!completed&&!ac.mem_reply_handle);
 }
}
'''
with tempfile.TemporaryDirectory() as d:
 exe=d+'/test'
 subprocess.run(['cc','-x','c','-std=c11','-fsanitize=undefined','-fno-sanitize-recover=all','-o',exe,'-'],input=code,text=True,check=True)
 subprocess.run([exe],check=True)
 print('PASS 72 send cases + 17 ASM MAP replies')
