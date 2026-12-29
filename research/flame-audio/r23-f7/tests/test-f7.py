#!/usr/bin/env python3
"""Actual production code functions: pinned full OEM table, packet chunks, fail-closed routing.
Only host synthetic callbacks and read-only authorized ext4 image input. Never sends APR.
"""
from pathlib import Path as P
import argparse,tempfile,subprocess as sp,hashlib
parser=argparse.ArgumentParser();parser.add_argument('kernel',type=P);parser.add_argument('image',type=P);a=parser.parse_args()
root=a.kernel/'sound/soc/qcom/qdsp6'
with a.image.open('rb') as f:
 assert hashlib.file_digest(f,'sha256').hexdigest()=='ab5a7da5bccbd081ed6b4e4e60fe4754f576b31999018cfa3a15779f839c67e1'
load=lambda n:sp.check_output(['debugfs','-R','cat /etc/acdbdata/OEM/sm8150-iaxxx-flame-snd-card/'+n+'_cal.acdb',str(a.image)],stderr=sp.DEVNULL)
raw=load('Speaker')+load('Global')
s=(root/'q6adm.c').read_text()
sender=s[s.index('static int q6adm_flame_set_part('):s.index('\n#endif',s.index('int q6adm_flame_set_batch('))]
r=(root/'q6routing.c').read_text()
routing=r[r.index('int q6routing_flame_stream_open('):r.index('\nvoid q6routing_flame_stream_quarantine(')]
wire=r'''
#include <stdio.h>
#include <stdint.h>
#include <stddef.h>
#include <stdbool.h>
#include <string.h>
#include <stdlib.h>
#include <errno.h>
#include <assert.h>
#include <openssl/sha.h>
typedef uint32_t u32; typedef uint16_t u16; typedef int32_t s32; typedef uint8_t u8;
#define ARRAY_SIZE(a) (sizeof(a)/sizeof(*(a)))
static inline u32 get_unaligned_le32(const u8*p){return (u32)p[0]|(u32)p[1]<<8|(u32)p[2]<<16|(u32)p[3]<<24;}
static inline void put_unaligned_le32(u32 v,u8*p){for(int i=0;i<4;i++)p[i]=(u8)(v>>(8*i));}
static inline void sha256(const u8*p,size_t n,u8 out[32]){SHA256(p,n,out);}
#include "flame-media-wire.h"
#include "linux/soc/qcom/flame-apr-space.h"
#define APR_HDR_SIZE 20
#define APR_SEQ_CMD_HDR_FIELD 0x0250
#define INVALID_COPP_ID 0xff
#define ADM_PATH_PLAYBACK 1
#define TERTIARY_TDM_RX_0 90
#define LEGACY_PCM_MODE 0
#define GFP_KERNEL 0
#define kzalloc(n,g) calloc(1,n)
#define kfree_sensitive free
#define static_assert _Static_assert
struct q6adm {};
struct q6copp {
 bool flame_exclusive,opened,uncertain; int id,path,afe_port,channels,rate,mode,acdb_id,app_type,topology,bit_width;
 struct q6adm *adm;
};
struct apr_hdr {u16 hdr_field,pkt_size;u8 reserved[4];u16 src_port,dest_port;u32 token,opcode;};
struct apr_pkt {struct apr_hdr hdr;u8 payload[];};
enum q6adm_sync_outcome {Q6ADM_NOT_SENT,Q6ADM_REJECTED,Q6ADM_ACKNOWLEDGED,Q6ADM_UNKNOWN};
static const struct fm_profile *expected_profile;
static int sent,expected_batch,remote_error;static bool emulate_unack;
static int q6afe_get_port_id(int port){assert(port==TERTIARY_TDM_RX_0);return 0x9020;}
static int q6adm_apr_send_sync(struct q6adm *a,struct apr_pkt *pkt,u32 response,u16*id,enum q6adm_sync_outcome *outcome,bool strict){
 assert(a&&strict&&!id&&response==FM_ADM_SET&&pkt->hdr.opcode==FM_ADM_SET&&pkt->hdr.src_port==0x9020&&pkt->hdr.dest_port==3);
 u32 n=expected_batch<0?FM_ADM_N:fm_adm_batch_size(expected_batch);
 assert(pkt->hdr.pkt_size==36+n&&pkt->hdr.hdr_field==APR_SEQ_CMD_HDR_FIELD);
 for(int i=0;i<12;i++)assert(pkt->payload[i]==0);
 assert(get_unaligned_le32(pkt->payload+12)==n);
 assert(!memcmp(pkt->payload+16,expected_profile->adm_data+(expected_batch==1?FM_ADM_PREFIX_N:0),n));
 sent++;*outcome=remote_error||emulate_unack?Q6ADM_UNKNOWN:Q6ADM_ACKNOWLEDGED;return remote_error;
}
'''+sender+r'''
int main(void){
 u8 *spk=malloc(FM_SPEAKER_SIZE),*global=malloc(FM_GLOBAL_SIZE);
 assert(spk&&global&&fread(spk,1,FM_SPEAKER_SIZE,stdin)==FM_SPEAKER_SIZE&&fread(global,1,FM_GLOBAL_SIZE,stdin)==FM_GLOBAL_SIZE&&getchar()==EOF);
 unsigned mutations=0;
 for(unsigned mode=1;mode<=2;mode++)for(unsigned rx=513;rx<=514;rx++){
  struct fm_profile p;u8 full[16+FM_ADM_N],small[16+FM_ADM_PREFIX_N],large[16+FM_ADM_LAST_N];
  assert(!fm_load_profile_rx(&p,mode,rx,spk,FM_SPEAKER_SIZE,global,FM_GLOBAL_SIZE));
  assert(!fm_pack_pp(&p,FM_ADM_SET,full,sizeof(full))&&!fm_pack_adm_batch(&p,0,small,sizeof(small))&&!fm_pack_adm_batch(&p,1,large,sizeof(large)));
  assert(!memcmp(full+16,small+16,FM_ADM_PREFIX_N)&&!memcmp(full+16+FM_ADM_PREFIX_N,large+16,FM_ADM_LAST_N));
  assert(get_unaligned_le32(small+12)==148&&get_unaligned_le32(large+12)==4016);
  assert(get_unaligned_le32(large+16)==0x1000d011&&get_unaligned_le32(large+24)==0x1000d120&&get_unaligned_le32(large+28)==4000);
  for(unsigned i=0;i<12;i++)assert(!large[i]&&!small[i]);
  for(unsigned i=0;i<FM_ADM_N;i++){
   p.adm_data[i]^=1;
   assert(fm_pack_adm_batch(&p,0,small,sizeof(small))==-EBADMSG);
   assert(fm_pack_adm_batch(&p,1,large,sizeof(large))==-EBADMSG);
   p.adm_data[i]^=1;mutations+=2;
  }
  assert(fm_pack_adm_batch(&p,2,small,sizeof(small))==-EINVAL);
  assert(fm_pack_adm_batch(&p,1,large,sizeof(large)-1)==-EMSGSIZE);
  struct q6adm a;struct q6copp c={.flame_exclusive=true,.opened=true,.id=3,.path=ADM_PATH_PLAYBACK,.afe_port=TERTIARY_TDM_RX_0,.channels=2,.rate=48000,.acdb_id=p.rx_acdb,.app_type=p.app,.topology=p.adm_top,.bit_width=p.bits,.adm=&a};
  expected_profile=&p;sent=0;expected_batch=0;remote_error=0;emulate_unack=false;
  assert(!q6adm_flame_set_batch(&c,&p,0)&&sent==1);
  expected_batch=1;assert(!q6adm_flame_set_batch(&c,&p,1)&&sent==2);
  expected_batch=-1;assert(!q6adm_flame_set(&c,&p)&&sent==3); /* old stopped factory path unchanged */
  expected_batch=0;remote_error=-ETIMEDOUT;assert(q6adm_flame_set_batch(&c,&p,0)==-ETIMEDOUT&&sent==4);
  expected_batch=1;remote_error=-EINVAL;assert(q6adm_flame_set_batch(&c,&p,1)==-EINVAL&&sent==5);
  remote_error=0;emulate_unack=true;assert(q6adm_flame_set_batch(&c,&p,1)==-EPROTO&&sent==6);
  assert(q6adm_flame_set_batch(&c,&p,2)==-EINVAL&&sent==6);
  c.flame_exclusive=false;assert(q6adm_flame_set_batch(&c,&p,0)==-EINVAL&&sent==6);
  printf("profile=%u rx=%u exact 4164-byte record coverage, APR184+4052, old factory4200, strict ACK and error propagation PASS\n",mode,rx);
 }
 printf("%u whole-table single-byte mutations rejected by both batch encoders; no remote action\n",mutations);
}
'''
route=r'''
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <assert.h>
#include <errno.h>
#define FM_ADM_BATCHES 2
#define FLAME_ADM_PP_PREFIX_PACKET 184
#define FLAME_ADM_PP_LAST_PACKET 4052
#define TERTIARY_TDM_RX_0 2
#define MAX_SESSIONS 8
#define MAX_COPPS_PER_PORT 8
#define ADM_PATH_PLAYBACK 1
#define LEGACY_PCM_MODE 0
#define READ_ONCE(x) (x)
#define IS_ERR(x) ((uintptr_t)(x)>=(uintptr_t)-4095)
#define PTR_ERR(x) ((long)(x))
#define ERR_PTR(x) ((struct q6copp*)(long)(x))
#define set_bit(i,m) (*(m)|=1UL<<(i))
struct fm_profile {unsigned int app,bits,rx_acdb;}; struct q6copp{};struct snd_soc_card{};
struct flame_audio_owner {int *lock;};struct flame_core_global_ack {int *afe;};
struct route_payload {int num_copps,port_id[8],copp_idx[8],session_id;};
struct session_data {int port_id;unsigned long copp_map;bool flame_protected,flame_unknown;void *flame_owner;int sample_rate,channels,path_type,bits_per_sample,app_type,acdb_id,fedai_id;struct q6copp*copps[8];};
struct msm_routing_data {void*dev;int lock;struct session_data sessions[MAX_SESSIONS],port_data[8];};
static struct msm_routing_data d,*routing_data=&d; static struct q6copp c;
static unsigned calls,failure,prepare_count,send_count,quarantine,terminal,acks;
static bool mk_open;
static int gate(void){calls++;return calls==failure?-EIO:0;}
static void lockdep_assert_held(void*l){assert(l);}
static void mutex_lock(void*l){assert(l);}
static void mutex_unlock(void*l){assert(l);}
static void dev_err(void*d,const char*fmt,...){(void)d;(void)fmt;}
#define dev_err_ratelimited dev_err
static void dev_info(void*d,const char*fmt,...){(void)d;if(strstr(fmt,"OPEN/MATRIX/PP ACK"))terminal++;else if(strstr(fmt,"PP batch="))acks++;}
static int flame_machine_normal_owner_check_locked(void*o,void*c,void*d){assert(o&&!c&&d);return gate();}
static int flame_audio_owner_pcm_profile_check_locked(void*o,void*c,int fe,const void*p,const void*t){assert(o&&c&&fe==4&&p&&t);return gate();}
static struct q6copp*q6adm_flame_open_exclusive(void*d,const void*p){assert(d&&p&&!mk_open);int ret=gate();if(ret)return ERR_PTR(ret);mk_open=true;return &c;}
static int q6adm_get_copp_id(struct q6copp*v){assert(v==&c&&mk_open);int ret=gate();return ret?ret:3;}
static int q6adm_matrix_map(void*d,int path,struct route_payload p,int mode){assert(d&&path==1&&p.num_copps==1&&p.port_id[0]==2&&p.copp_idx[0]==3&&p.session_id==5&&mode==0);return gate();}
static int flame_apr_prepare(void*t,unsigned bytes){assert(t&&prepare_count<2&&bytes==(prepare_count==0?184:4052)&&prepare_count==send_count);prepare_count++;return gate();}
static int q6adm_flame_set_batch(struct q6copp*v,const struct fm_profile*p,unsigned batch){assert(v==&c&&p&&batch==send_count&&prepare_count==send_count+1);send_count++;return gate();}
static void q6adm_flame_quarantine(struct q6copp*v){assert(v==&c&&mk_open);quarantine++;}
'''+routing+r'''
int main(void){
 struct fm_profile p={.app=69936,.bits=16,.rx_acdb=513};struct snd_soc_card card;
 int x=1;struct flame_audio_owner o={.lock=&x};struct flame_core_global_ack t={.afe=&x};
 for(unsigned f=0;f<=16;f++){
  memset(&d,0,sizeof(d));d.dev=&x;d.sessions[4].port_id=2;d.port_data[2]=(struct session_data){.sample_rate=48000,.channels=2,.path_type=1,.bits_per_sample=32};
  calls=prepare_count=send_count=quarantine=terminal=acks=0;failure=f;mk_open=false;
  int ret=q6routing_flame_stream_open(&o,&card,4,5,&p,&t);
  if(!f){assert(!ret&&calls==16&&prepare_count==2&&send_count==2&&acks==2&&terminal==1&&!quarantine&&d.sessions[4].flame_protected&&!d.sessions[4].flame_unknown);}
  else {assert(ret<0&&calls==f&&!terminal&&send_count<=2&&prepare_count<=2);assert(quarantine==(f>=4));if(f>=5)assert(d.sessions[4].flame_unknown);}
 }
 puts("17 actual q6routing sequence cases PASS: all distinct per-batch precondition/intent/SET/post gates; first failure stops, quarantine holds, no inferred terminal ACK.");
}
'''

g=(a.kernel/'drivers/rpmsg/qcom_glink_native.c').read_text()
glink_production=g[g.index('static bool flame_available('):g.index('\n#endif',g.index('int flame_glink_prepare('))]
glink=r'''
#include <stdbool.h>
#include <stdint.h>
#include <stddef.h>
#include <string.h>
#include <stdio.h>
#include <errno.h>
#include <assert.h>
#define FLAME_ADM_PP_PREFIX_PACKET 184U
#define FLAME_ADM_PP_LAST_PACKET 4052U
#define READ_ONCE(x) (x)
#define dev_info(...) ((void)0)
#define spin_lock_irqsave(lock,flags) do{(void)(lock);(flags)=0;}while(0)
#define spin_unlock_irqrestore(lock,flags) do{(void)(lock);(void)(flags);}while(0)
struct glink_core_rx_intent {bool in_use;size_t size;};
struct idr {struct glink_core_rx_intent list[4];int n;};
#define idr_for_each_entry(db,ent,id) for((id)=0;(id)<(db)->n&&((ent)=&(db)->list[id]);(id)++)
struct qcom_glink_pipe {unsigned length;};
struct qcom_glink {void*dev;bool intentless,abort_tx;struct qcom_glink_pipe*tx_pipe;};
struct glink_channel;
struct rpmsg_endpoint {const void*ops;struct glink_channel*priv;};
struct glink_channel {struct qcom_glink*glink;const char*name;int intent_lock;struct idr riids;};
static const int glink_endpoint_ops=1;
static struct glink_channel *to_glink_channel(struct rpmsg_endpoint*e){return e->priv;}
static unsigned requests,replybytes;static int requestret;
static int qcom_glink_request_intent(struct qcom_glink*g,struct glink_channel*c,size_t bytes,bool bounded){
 assert(g==c->glink&&bounded&&bytes);requests++;
 if(!requestret&&replybytes){assert(c->riids.n<4);c->riids.list[c->riids.n++]=(struct glink_core_rx_intent){.size=replybytes};}
 return requestret;
}
'''+glink_production+r'''
int main(void){
 struct qcom_glink_pipe pipe={.length=4096};struct qcom_glink g={.tx_pipe=&pipe};
 struct glink_channel c={.glink=&g,.name="apr_audio_svc"};struct rpmsg_endpoint e={.ops=&glink_endpoint_ops,.priv=&c};
 unsigned allowed[]={184,4052,4200,1340,572};
 pipe.length=8192; c.riids.list[0].size=4096;c.riids.list[1].size=8192;c.riids.n=2;
 for(unsigned i=0;i<sizeof(allowed)/sizeof(*allowed);i++)assert(!flame_glink_prepare(&e,allowed[i])&&!requests);
 for(unsigned i=0;i<=8192;i++)if(i!=184&&i!=4052&&i!=4200&&i!=1340&&i!=572)assert(flame_glink_prepare(&e,i)==-EINVAL&&!requests);
 pipe.length=4096;assert(flame_glink_prepare(&e,4200)==-EMSGSIZE&&!requests);
 assert(!flame_glink_prepare(&e,4052)&&!requests);
 c.riids.list[1].in_use=true;c.riids.list[0].in_use=true;
 assert(flame_largest_free_intent(&c)==0);requestret=-ETIMEDOUT;
 assert(flame_glink_prepare(&e,4052)==-ETIMEDOUT&&requests==1);
 requestret=0;replybytes=100;assert(flame_glink_prepare(&e,4052)==-ENOBUFS&&requests==2);
 replybytes=4096;assert(!flame_glink_prepare(&e,4052)&&requests==3);
 assert(!flame_glink_prepare(&e,184)&&requests==3&&flame_largest_free_intent(&c)==4096);
 c.name="other";assert(flame_glink_prepare(&e,184)==-ENODEV&&requests==3);
 c.name="apr_audio_svc";g.abort_tx=true;assert(flame_glink_prepare(&e,184)==-ENODEV&&requests==3);
 g.abort_tx=false;g.intentless=true;c.riids.n=0;assert(!flame_glink_prepare(&e,4052)&&requests==3);
 e.ops=NULL;assert(flame_glink_prepare(&e,184)==-EINVAL&&requests==3);
 puts("8193 GLINK size whitelist cases plus existing/busy/timeout/undersized/new intent/abort/channel/intentless cases PASS; at most one request, no TX.");
}
'''

with tempfile.TemporaryDirectory() as d:
 t=P(d)
 for name,code,data in [('wire',wire,raw),('route',route,None),('glink',glink,None)]:
  c=t/(name+'.c');c.write_text(code);exe=t/name
  args=['cc','-std=gnu11','-O2','-Wall','-fsanitize=undefined',str(c),'-o',str(exe)]
  if name=='wire':
   inc=t/'linux/soc/qcom';inc.mkdir(parents=True,exist_ok=True);(inc/'flame-apr-space.h').write_text((a.kernel/'include/linux/soc/qcom/flame-apr-space.h').read_text())
   args+=['-I'+str(root),'-I'+str(t),'-lcrypto']
  sp.run(args,check=True)
  sp.run([str(exe)],input=data,check=True)
