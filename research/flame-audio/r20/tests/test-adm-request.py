#!/usr/bin/env python3
"""Actual ADM OPEN_V5 packet builder: protected stock RX unavailable echo endpoint only."""
from pathlib import Path
import subprocess,tempfile,sys
s=(Path(sys.argv[1])/'sound/soc/qcom/qdsp6/q6adm.c').read_text()
structs=s[s.index('struct q6adm_cmd_device_open_v5 {'):s.index('struct q6adm_cmd_matrix_map_routings_v5 {')]
func=s[s.index('static int q6adm_device_open('):s.index('/**\n * q6adm_open()',s.index('static int q6adm_device_open('))]
pre=r'''
#include <stdint.h>
#include <stddef.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <assert.h>
#include <errno.h>
typedef uint8_t u8;typedef uint16_t u16;typedef uint32_t u32;
#define __packed __attribute__((packed))
#define APR_HDR_SIZE 20
#define APR_HDR_FIELD(t,n,v) (((t)<<8)|((n)<<4)|(v))
#define APR_MSG_TYPE_SEQ_CMD 2
#define APR_HDR_LEN(x) ((x)/4)
#define APR_PKT_VER 0
#define ADM_CMD_DEVICE_OPEN_V5 0x10326
#define ADM_CMDRSP_DEVICE_OPEN_V5 0x10329
#define ADM_LEGACY_DEVICE_SESSION 0
#define ADM_PATH_PLAYBACK 1
#define GFP_KERNEL 0
struct apr_hdr {u16 hdr_field,pkt_size;u8 src_svc,src_domain;u16 src_port;u8 dest_svc,dest_domain;u16 dest_port;u32 token,opcode;} __packed;
struct apr_pkt{struct apr_hdr hdr;};
struct q6adm {int copps_list_lock;};struct q6copp{bool flame_exclusive,opened,uncertain;u16 id;};
enum q6adm_sync_outcome{Q6ADM_NOT_SENT,Q6ADM_REJECTED,Q6ADM_ACKNOWLEDGED,Q6ADM_UNKNOWN};
static int fault,expected_path,expected_bits,calls;static bool protected;
#define spin_lock_irqsave(l,f) do { assert(!*(l));*(l)=1;(f)=0; } while(0)
#define spin_unlock_irqrestore(l,f) do { assert(*(l));*(l)=0;(void)(f); } while(0)
static int q6afe_get_port_id(int id){assert(id==0x42);return fault==1?-EINVAL:0x9020;}
static void*kzalloc(size_t n,int g){assert(n==48);return fault==2?NULL:calloc(1,n);}
static void kfree(void*p){free(p);}
static int q6dsp_map_channels(u8*m,int n){assert(n==2);if(fault==3)return -EINVAL;m[0]=1;m[1]=2;return 0;}
'''
mock=r'''
static int q6adm_apr_send_sync(struct q6adm*a,struct apr_pkt*p,u32 resp,u16*id,enum q6adm_sync_outcome*o,bool strict){
 (void)a;calls++;assert(p->hdr.hdr_field==0x0250&&p->hdr.pkt_size==48&&p->hdr.src_port==0x9020&&p->hdr.dest_port==0x9020&&p->hdr.opcode==ADM_CMD_DEVICE_OPEN_V5&&resp==ADM_CMDRSP_DEVICE_OPEN_V5&&strict==protected);
 struct q6adm_cmd_device_open_v5*v=(void*)((u8*)p+20);assert(!v->flags&&v->mode_of_operation==expected_path&&v->endpoint_id_1==0x9020&&v->topology_id==0x10000aaa&&v->dev_num_channel==2&&v->bit_width==expected_bits&&v->sample_rate==48000);
 assert(v->endpoint_id_2==(protected&&expected_path==ADM_PATH_PLAYBACK?0xffff:0));assert(v->dev_channel_mapping[0]==1&&v->dev_channel_mapping[1]==2);
 if(fault==4){*o=Q6ADM_UNKNOWN;return -ETIMEDOUT;}if(fault==5){*o=Q6ADM_REJECTED;return -EINVAL;}*o=Q6ADM_ACKNOWLEDGED;*id=12;return 0;
}
'''
post=r'''
int main(void){unsigned n=0;for(int prot=0;prot<2;prot++)for(int path=1;path<=2;path++)for(int bits=16;bits<=24;bits+=8)for(fault=0;fault<6;fault++){
 struct q6adm a={0};struct q6copp c={.flame_exclusive=prot};protected=prot;expected_path=path;expected_bits=bits;calls=0;
 int ret=q6adm_device_open(&a,&c,0x42,path,0x10000aaa,2,bits,48000);assert((!fault)==(!ret));assert(calls==(fault==0||fault>=4));assert(c.opened==(!fault)&&c.uncertain==(fault==4));if(!fault)assert(c.id==12);n++;
}printf("PASS %u actual ADM OPEN_V5 request and error paths; protected-only explicit OEM endpoint2\\n",n);}
'''
with tempfile.TemporaryDirectory() as td:
 p=Path(td)/'test.c';p.write_text(pre+structs+mock+func+post);exe=Path(td)/'test';subprocess.run(['cc','-Wall','-Werror','-fsanitize=undefined','-fno-sanitize-recover=all',str(p),'-o',str(exe)],check=True);subprocess.run([str(exe)],check=True)
