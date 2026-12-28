#!/usr/bin/env python3
"""Exercise actual CORE request builder, dispatcher, txn and owner transitions.
All hardware/transport and DMA owner APIs mocked; no real send, data or device.
"""
from pathlib import Path
import sys,subprocess,tempfile
assert len(sys.argv)==2
p=Path(sys.argv[1])/'sound/soc/qcom/qdsp6'
h='\n'.join(x for x in (p/'flame-avcs-v3-transaction.h').read_text().splitlines() if not x.startswith('#include'))
c='\n'.join(x for x in (p/'flame-avcs-v3-transaction.c').read_text().splitlines() if not x.startswith('#include'))
q=(p/'q6core.c').read_text()
reply=q[q.index('static bool q6core_flame_v3_reply('):q.index('\n#endif',q.index('static bool q6core_flame_v3_reply('))]
transport=q[q.index('#define FL_V3_STOCK_TIMEOUT_MS'):q.index('void q6core_flame_v3_invalidate_owner(')]
dma=(p/'flame-core-cal-dma.h').read_text();dh=dma[dma.index('enum flame_core_cal_dma_authority {'):dma.index('int flame_core_cal_dma_prepare_v3_locked(')]
l=(p/'flame-fixed-global-lease.c').read_text();lh=(p/'flame-fixed-global-lease.h').read_text();g=(p/'flame-global-topology.h').read_text();ledger=(p/'flame-audio-cal-ledger.h').read_text()
lease_structs=g[g.index('enum flame_core_global_ack_kind {'):g.index('/* Preflight exact pinned ADSP CORE/AFE pair')]+lh[lh.index('enum flame_fixed_global_stage {'):lh.index('int flame_fixed_global_open(')]+ledger[ledger.index('struct flame_audio_cal_registration {'):ledger.index('/* One actual endpoint owner session')]+l[l.index('struct flame_fixed_global_v3_source {'):l.index('static void flame_global_drop_v3')]
lease_code=l[l.index('static bool flame_global_same('):l.index('int flame_fixed_global_open(')]+l[l.index('static bool flame_global_registration('):l.index('int flame_fixed_global_adopt(')]+l[l.index('static int flame_global_v3_phase_check_locked('):l.index('int flame_fixed_global_v3_source_copy_locked(')]+l[l.index('int flame_fixed_global_v3_commit_locked('):l.index('int flame_fixed_global_dealloc(')]+l[l.index('int flame_fixed_global_ticket('):l.index('int flame_fixed_global_close_known(')]
bridge=q[q.index('int q6core_flame_global_pair_check('):q.index('/*\n * R12 isolation only.')]
pre=r'''
#include <stdint.h>
#include <stdbool.h>
#include <stddef.h>
#include <assert.h>
#include <errno.h>
#include <stdio.h>
#include <string.h>
#include <stdarg.h>
typedef uint8_t u8; typedef uint16_t u16; typedef uint32_t u32; typedef uint64_t u64; typedef int64_t s64;typedef u16 __le16;typedef u32 __le32;typedef int32_t s32;
typedef struct {s64 x;} atomic64_t;
#define ATOMIC64_INIT(x) {(x)}
static s64 atomic64_read(atomic64_t*a){return a->x;}
static s64 atomic64_cmpxchg(atomic64_t*a,s64 old,s64 new){s64 before=a->x;if(before==old)a->x=new;return before;}
struct kernel_param {int x;};
struct kernel_param_ops {int (*get)(char*,const struct kernel_param*);};
#define module_param_cb(n,op,p,perm) static const struct kernel_param_ops *n __attribute__((used))=op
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
#define APR_SEQ_CMD_HDR_FIELD 0x0250
#define APR_HDR_FIELD_MT(h) (((h)&0x0300)>>8)
#define APR_HDR_FIELD_VER(h) ((h)&0x000f)
#define APR_HDR_FIELD_SIZE_BYTES(h) ((((h)&0xf0)>>4)*4)
#define __packed __attribute__((packed))
#define BIT(n) (1UL<<(n))
#undef static_assert
#define static_assert(x) _Static_assert(x,#x)
#define cpu_to_le16(x) (x)
#define cpu_to_le32(x) (x)
struct apr_hdr {u16 hdr_field,pkt_size;u8 src_svc,src_domain;u16 src_port;u8 dest_svc,dest_domain;u16 dest_port;u32 token,opcode;} __packed;
struct apr_pkt {struct apr_hdr hdr;};
struct apr_resp_pkt {struct apr_hdr hdr;void *payload;int payload_size;};
struct device{struct device *parent;};struct apr_device{struct device dev;};struct q6core;
struct mutex{int held;};struct dma_buf{bool valid;};
#define FLAME_GLOBAL_V3_FIXED_BYTES 4060U
#define FLAME_ACDB_TOPOLOGY_V3_BYTES 4060U
#define FLAME_CORE_CUSTOM_TOPOLOGIES 39
#define FLAME_TOPOLOGY_INSTANCE_V3 1
#define CONFIG_SND_SOC_QDSP6_FLAME_AVCS_V3_FACTORY 1
static u32 get_unaligned_le32(const void*v){const u8*p=v;return (u32)p[0]|(u32)p[1]<<8|(u32)p[2]<<16|(u32)p[3]<<24;}
'''
mock=r'''
#define FLAME_CORE_TOPOLOGY_UNREGISTERED 0
#define FLAME_CORE_TOPOLOGY_PENDING 1
#define FLAME_CORE_TOPOLOGY_UNKNOWN 2
#define FLAME_CORE_TOPOLOGY_V3_FACTORY_REGISTERED 3
#define FLAME_CORE_TOPOLOGY_V3_HAL_REGISTERED 4
#define FLAME_CORE_TOPOLOGY_REGISTERED 5
struct q6core {int lock,topology_lock,topology_done,topology_state;bool topology_live,get_state_supported;u32 avcs_state,topology_token;u64 v3_generation,v3_ready_generation,v3_ready_at;const struct apr_device *v3_ready_afe;struct apr_device *adev;struct flame_avcs_v3_txn v3_txn;};
struct flame_core_cal_dma {int state;int releases;bool quarantine;u32 addr,handle;bool factory;};
static struct device router;static struct apr_device apr,afe,foreign;static struct q6core core;static struct flame_core_cal_dma own;static int source;static struct flame_fixed_global_lease lease;static struct flame_fixed_global_v3_source v3;static struct dma_buf buffer;static struct mutex owner_lock;static struct flame_audio_cal_registration reg;
static unsigned sends,reply_mode,target;static u32 tokens[3];static char logs[4096];static size_t logs_len;static unsigned jiffies=200;
static bool pending;static struct apr_hdr last_req;
#define msecs_to_jiffies(x) (x)
#define time_after(a,b) ((a)>(b))
#define spin_lock_irqsave(l,f) do { assert(!*(l));*(l)=1;(f)=0; } while(0)
#define spin_unlock_irqrestore(l,f) do { assert(*(l));*(l)=0;(void)(f); } while(0)
#define mutex_lock(l) do {assert(!*(l));*(l)=1;}while(0)
#define mutex_unlock(l) do {assert(*(l));*(l)=0;}while(0)
#define lockdep_assert_held(l) assert(*(int*)(l))
#define reinit_completion(x) (*(x)=0)
#define complete(x) (++*(x))
static void capture(const char*fmt,...){va_list a;va_start(a,fmt);int n=vsnprintf(logs+logs_len,sizeof(logs)-logs_len,fmt,a);va_end(a);assert(n>=0&&(size_t)n<sizeof(logs)-logs_len);logs_len+=n;}
#define dev_info(d,fmt,...) capture(fmt,##__VA_ARGS__)
#define dev_warn(d,fmt,...) capture(fmt,##__VA_ARGS__)
static bool q6core_flame_same_router(struct q6core*c,const struct apr_device*a){return c==&core&&a==&afe;}
static bool flame_audio_system_uncached_buffer(struct dma_buf*b,size_t*extent){if(b!=&buffer||!b->valid)return false;*extent=4096;return true;}
static int q6core_flame_require_adsp_ready(struct q6core*c){assert(c==&core);return c->avcs_state&&c->get_state_supported?0:-EAGAIN;}
static int flame_core_cal_dma_remote_identity_locked(struct flame_core_cal_dma*m,struct q6core*c,const struct apr_device*a,struct flame_core_cal_dma_identity*out){assert(m==&own&&c==&core&&a==&afe);if(m->state!=1)return -ESTALE;*out=(struct flame_core_cal_dma_identity){.authority=m->factory?FL_CORE_CAL_AUTH_FACTORY_KERNEL:FL_CORE_CAL_AUTH_HAL_TYPED,.source_identity=m->factory?(void*)m:(void*)&lease,.source_epoch=3,.binding_epoch=7};return 0;}
static int flame_core_cal_dma_begin_map_locked(struct flame_core_cal_dma*m,struct q6core*c,const struct apr_device*a,struct flame_core_cal_dma_map_region*out){assert(m==&own&&c==&core&&a==&afe&&m->state==1);m->state=2;*out=(struct flame_core_cal_dma_map_region){.addr_lsw=m->addr,.addr_msw=1,.map_bytes=4096};if(reply_mode==12)out->map_bytes=4095;return 0;}
static int flame_core_cal_dma_map_acked_locked(struct flame_core_cal_dma*m,struct q6core*c,const struct apr_device*a,u32 handle){assert(m==&own&&c==&core&&a==&afe&&m->state==2&&handle==0x12345678);m->handle=handle;m->state=3;return 0;}
static int flame_core_cal_dma_begin_register_locked(struct flame_core_cal_dma*m,struct q6core*c,const struct apr_device*a,struct flame_core_cal_dma_register_region*out){assert(m==&own&&c==&core&&a==&afe&&m->state==3);m->state=4;*out=(struct flame_core_cal_dma_register_region){.addr_lsw=m->addr,.addr_msw=1,.handle=m->handle,.payload_bytes=4060};if(reply_mode==13)out->handle++;return 0;}
static int flame_core_cal_dma_register_acked_locked(struct flame_core_cal_dma*m,struct q6core*c,const struct apr_device*a){assert(m==&own&&c==&core&&a==&afe&&m->state==4);m->state=5;return 0;}
static int flame_core_cal_dma_begin_unmap_locked(struct flame_core_cal_dma*m,struct q6core*c,const struct apr_device*a,u32*h){assert(m==&own&&c==&core&&a==&afe&&m->state==5);m->state=6;*h=m->handle;if(reply_mode==14)(*h)++;return 0;}
static int flame_core_cal_dma_unmap_acked_locked(struct flame_core_cal_dma*m,struct q6core*c,const struct apr_device*a){assert(m==&own&&c==&core&&a==&afe&&m->state==6&&sends==3&&core.v3_txn.stage==FL_V3_REMOTE_RELEASED);if(reply_mode==15)return -ESTALE;m->state=0;m->releases++;return 0;}
static int flame_core_cal_dma_cancel_map_unsent_locked(struct flame_core_cal_dma*m,struct q6core*c,const struct apr_device*a){assert(m==&own&&c==&core&&a==&afe&&!sends&&m->state==2);m->state=0;m->releases++;return 0;}
static int flame_core_cal_dma_release_locked(struct flame_core_cal_dma*m){assert(m==&own);if(m->state>1)return -EBUSY;if(m->state){m->state=0;m->releases++;}return 0;}
static void flame_core_cal_dma_quarantine_locked(struct flame_core_cal_dma*m){assert(m==&own);m->quarantine=true;}
static bool q6core_flame_v3_reply(struct q6core*c,const struct apr_resp_pkt*d);
static void emit_reply(struct apr_hdr h,unsigned mode){
 u32 words[2]={h.opcode,0};struct apr_resp_pkt r={.hdr={.hdr_field=0x0181,.pkt_size=40,.src_svc=3,.src_domain=4,.dest_svc=3,.dest_domain=5,.token=h.token,.opcode=APR_BASIC_RSP_RESULT},.payload=words,.payload_size=8};
 bool map=h.opcode==FL_V3_MAP_OPCODE;
 if(map&&mode==2){/* Basic success alone is not a handle or terminal ACK. */assert(q6core_flame_v3_reply(&core,&r));assert(!core.topology_done&&!core.v3_txn.handle);}
 if(mode==3||mode==4){words[1]=1;}
 else if(map){words[0]=0x12345678;r.hdr.opcode=FL_V3_MAP_REPLY;r.hdr.pkt_size=36;r.payload_size=4;if(mode==9)words[0]=0;}
 if(mode==7)r.hdr.src_svc=8;if(mode==8)r.hdr.token^=4;if(mode==10)r.hdr.pkt_size++;if(mode==11)r.hdr.opcode=0x10123;
 assert(q6core_flame_v3_reply(&core,&r));
}
static int apr_send_pkt(struct apr_device*adev,struct apr_pkt*p){
 assert(adev==&apr&&!core.topology_lock&&core.lock&&sends<3);unsigned phase=sends++;struct apr_hdr *h=&p->hdr;
 assert(h->hdr_field==0x0250&&h->src_port==0&&h->dest_port==0);assert(h->token&BIT(31));assert(!(h->token&BIT(30)));tokens[phase]=h->token;if(phase)assert(tokens[phase]!=tokens[phase-1]);
 const u8 *body=(const u8*)h+20; const u32 sz[]={40,36,24};const u32 opc[]={FL_V3_MAP_OPCODE,FL_V3_REGISTER_OPCODE,FL_V3_UNMAP_OPCODE};assert(h->pkt_size==sz[phase]&&h->opcode==opc[phase]);
 if(phase==0){u8 prefix[]={3,0,1,0,0,0,0,0};assert(!memcmp(body,prefix,sizeof(prefix)));assert(get_unaligned_le32(body+8)==own.addr&&get_unaligned_le32(body+12)==1&&get_unaligned_le32(body+16)==4096);}
 else if(phase==1){assert(get_unaligned_le32(body)==own.addr&&get_unaligned_le32(body+4)==1&&get_unaligned_le32(body+8)==0x12345678&&get_unaligned_le32(body+12)==4060);}
 else assert(get_unaligned_le32(body)==0x12345678);
 /* Mock only the actual normal APR router's peer assignment. */
 h->src_domain=5;h->dest_domain=4;h->src_svc=h->dest_svc=3;
 last_req=*h;unsigned m=phase==target?reply_mode:0;
 if(m==5)return h->pkt_size-1;
 if(m==6)return -EREMOTEIO;
 if(m==16){pending=false;return h->pkt_size;} /* timeout */
 if(m==1||m==4){emit_reply(*h,m);pending=false;}else pending=true;
 return h->pkt_size;
}
static unsigned long wait_for_completion_timeout(int*done,unsigned timeout){assert(!core.topology_lock&&timeout==1000);if(pending){pending=false;emit_reply(last_req,(sends-1)==target?reply_mode:0);}return *done?1:0;}
'''
post=r'''
static void fixture(bool factory,u32 addr,unsigned mode,unsigned phase){memset(&core,0,sizeof core);memset(&own,0,sizeof own);memset(logs,0,sizeof logs);memset(tokens,0,sizeof tokens);logs_len=0;sends=0;pending=false;reply_mode=mode;target=phase;core.topology_live=true;core.topology_state=FLAME_CORE_TOPOLOGY_UNREGISTERED;core.v3_generation=9;core.avcs_state=1;core.get_state_supported=true;core.adev=&apr;apr.dev.parent=&router;afe.dev.parent=&router;owner_lock.held=1;buffer.valid=true;reg=(struct flame_audio_cal_registration){.object=&buffer,.session_epoch=3,.type=39,.number=0,.body_version=0,.extent=4096};lease=(struct flame_fixed_global_lease){.lock=&owner_lock,.owner=&source,.epoch=3,.buffer=&buffer,.number=0,.extent=4096,.accepting=true,.stage=FLAME_GLOBAL_UNKNOWN,.v3_prepared=true,.v3_source=&v3};v3=(struct flame_fixed_global_v3_source){.lease=&lease,.owner=&source,.epoch=3,.buffer=&buffer,.core=&core,.afe=&afe};own.state=1;own.factory=factory;own.addr=addr;assert(!q6core_flame_v3_require_ready(&core,&afe));}
int main(void){unsigned cases=0;
 for(unsigned factory=0;factory<2;factory++)for(unsigned m=0;m<=2;m++)for(unsigned phase=0;phase<3;phase++){
  fixture(factory,phase&1?0x1fffe000:0x10000000,m,phase);struct flame_avcs_v3_ack a,b;int step=0;
  assert(!q6core_flame_v3_register(&core,&afe,&own,&a,&step));assert(step==53&&sends==3&&own.releases==1&&!own.quarantine&&core.v3_txn.stage==FL_V3_FINISHED);
  assert(a.variant==1&&a.bytes==4060&&a.coverage==15&&a.map_token==tokens[0]&&a.register_token==tokens[1]&&a.unmap_token==tokens[2]);
  assert(a.id.authority==(factory?FL_V3_AUTH_FACTORY:FL_V3_AUTH_HAL_TYPE39));assert(!q6core_flame_v3_ack_check(&core,&afe,&a));b=a;b.register_token++;assert(q6core_flame_v3_ack_check(&core,&afe,&b)<0);assert(q6core_flame_v3_ack_check(&core,&foreign,&a)<0);
  struct flame_core_global_ack normal;
  if(factory){assert(flame_fixed_global_v3_commit_locked(&lease,&source,3,&reg,&v3,&core,&afe,&own,&a)<0&&lease.stage==FLAME_GLOBAL_UNKNOWN);}
  else {
   b=a;b.id.source_owner=&source;assert(flame_fixed_global_v3_commit_locked(&lease,&source,3,&reg,&v3,&core,&afe,&own,&b)<0&&lease.stage==FLAME_GLOBAL_UNKNOWN);
   b=a;b.id.dma_owner=&source;assert(flame_fixed_global_v3_commit_locked(&lease,&source,3,&reg,&v3,&core,&afe,&own,&b)<0);
   b=a;b.unmap_token++;assert(flame_fixed_global_v3_commit_locked(&lease,&source,3,&reg,&v3,&core,&afe,&own,&b)<0);
   assert(flame_fixed_global_v3_commit_locked(&lease,&source,4,&reg,&v3,&core,&afe,&own,&a)<0);
   assert(!flame_fixed_global_v3_commit_locked(&lease,&source,3,&reg,&v3,&core,&afe,&own,&a)&&lease.stage==FLAME_GLOBAL_ACKED);
   assert(!flame_fixed_global_ticket(&lease,&source,3,&core,&afe,&normal)&&normal.kind==FLAME_CORE_ACK_HAL_V3&&normal.transaction==a.register_token);
   assert(!q6core_flame_global_ack_check(&core,&afe,&normal));
  }
  core.v3_generation++;assert(q6core_flame_v3_ack_check(&core,&afe,&a)<0);assert(flame_fixed_global_ticket(&lease,&source,3,&core,&afe,&normal)<0&&lease.stage==FLAME_GLOBAL_UNKNOWN);cases++;
 }
 for(unsigned m=3;m<=16;m++)for(unsigned phase=0;phase<3;phase++){
  if(m==9&&phase!=0)continue;if(m>=12&&m<=15&&phase!=0)continue;
  fixture(false,0x1fffe000,m,phase);struct flame_avcs_v3_ack a;int step=0;memset(&a,0xaa,sizeof a);
  assert(q6core_flame_v3_register(&core,&afe,&own,&a,&step)<0);assert(!a.map_token&&!a.register_token&&!a.unmap_token&&q6core_flame_v3_ack_check(&core,&afe,&a)<0);assert(flame_fixed_global_v3_commit_locked(&lease,&source,3,&reg,&v3,&core,&afe,&own,&a)<0&&lease.stage==FLAME_GLOBAL_UNKNOWN);
  unsigned expected=phase+1;if(m==12)expected=0;if(m==13)expected=1;if(m==14)expected=2;if(m==15)expected=3;assert(sends==expected);
  if(m==12){assert(own.releases==1&&!own.quarantine);}
  else {assert(!own.releases&&own.quarantine&&core.v3_txn.stage==FL_V3_UNKNOWN&&core.topology_state==FLAME_CORE_TOPOLOGY_UNKNOWN);}
  if(m==3||m==4){assert(core.v3_txn.remote_status==1&&strstr(logs,"matched_reject=1 status=0x00000001"));assert(strstr(logs,"called=1 exact_send=1"));}
  else {assert(!core.v3_txn.remote_status&&strstr(logs,"matched_reject=0 status=0x00000000"));}
  if(m==5||m==6)assert(strstr(logs,"called=1 exact_send=0"));
  /* Unknown state cannot authorize any new remote packet. */
  unsigned before=sends;assert(q6core_flame_v3_register(&core,&afe,&own,&a,&step)<0&&sends==before);cases++;
 }
 printf("PASS %u full production CORE request/transport/OEM terminal ACK/actual typed lease bridge/real-state ticket paths (mock hardware only)\\n",cases);
}
'''
assert sys.byteorder=='little'
with tempfile.TemporaryDirectory(prefix='flame-stage5-test-') as td:
 f=Path(td)/'test.c';f.write_text('\n'.join((pre,h,dh,lease_structs,c,mock,reply,transport,bridge,lease_code,post)));exe=Path(td)/'test';subprocess.run(['cc','-std=gnu11','-Wall','-Wextra','-Werror','-Wno-unused-parameter','-Wno-misleading-indentation','-Wno-sign-compare','-fsanitize=undefined','-fno-sanitize-recover=all',str(f),'-o',str(exe)],check=True);subprocess.run([str(exe)],check=True)
