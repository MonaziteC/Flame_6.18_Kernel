"""Compiles actual new kernel UAPI and owner ACK functions with independent
test doubles only for surrounding authorities. Host only; not a DSP ACK."""
import subprocess,re,tempfile
from pathlib import Path
from sys import argv
D=Path(__file__).parent; Q=Path(argv[1]) if len(argv)>1 else D/'b/sound/soc/qcom/qdsp6'
def function(n,src):
 m=re.search(r'^(?:static )?int '+n+r'\(',src,re.M)
 return src[m.start():src.index('\n}',m.start())+2]
owner=(Q/'flame-audio-owner.c').read_text(); uapi=(Q/'flame-audio-cal-uapi.c').read_text()
header=r"""
#include <stdint.h>
#include <stdbool.h>
#include <stdio.h>
#include <assert.h>
#include <string.h>
#include <errno.h>
typedef unsigned int u32;typedef int s32;typedef uint64_t u64;typedef unsigned char u8;
struct flame_core_global_ack {unsigned int token;};
struct snd_pcm_substream { int fedai; };
struct fm_profile {unsigned int rx_acdb;};
struct flame_audio_owner_session {unsigned int accepting,clean_standby,pcm_acked_acdb,media_retired; u64 guard_generation,media_guard_generation;struct {u64 generation;unsigned live;} guard; int media_fedai;struct snd_pcm_substream *media_runtime;struct flame_core_global_ack media_ticket;};
struct flame_audio_owner {struct flame_audio_owner_session *session;void *lock,*card;unsigned int output_fault,amp_fault;};
#define lockdep_assert_held(x) ((void)(x))
#define MSM_FRONTEND_DAI_MULTIMEDIA5 4
static int profile_error,vol_error,ticket_error,vol_calls;
static int flame_owner_media_runtime_matches(struct flame_audio_owner *o, struct snd_pcm_substream *s,int fd){return s&&s->fedai==fd;}
static int flame_owner_media_ticket_equal(const struct flame_core_global_ack*a,const struct flame_core_global_ack*b){return a->token&&a->token==b->token;}
static int flame_audio_owner_pcm_profile_check_locked(struct flame_audio_owner *o,void*c,int f,const struct fm_profile*p,const struct flame_core_global_ack*t){return profile_error;}
static int flame_owner_current_media_ticket_locked(struct flame_audio_owner *o,struct flame_audio_owner_session*s,const struct flame_core_global_ack*t){return ticket_error;}
static int flame_audio_owner_safe_volume_policy_locked(struct flame_audio_owner *o,u64 gen,u32 app,u32 rx){vol_calls++;assert(rx==514);assert(app==69936||app==69940);return vol_error;}
enum {FLAME_ADM_TOPOLOGY=9,FLAME_ADM_AUDPROC=11,FLAME_ADM_AUDVOL=12,FLAME_ASM_TOPOLOGY=13,FLAME_ASM_AUDSTRM=15};
enum {FLAME_MEDIA_CAL_NONE,FLAME_MEDIA_CAL_TOPOLOGY_METADATA,FLAME_MEDIA_CAL_BUFFER_METADATA,FLAME_MEDIA_CAL_EMPTY_VOLUME};
struct flame_audio_cal_base {s32 data_size, version, type, type_size, body_version,buffer_number,extent,fd;};
struct flame_media_cal_desc {int type,kind; s32 slot, acdb_id, path,sample_rate,app_type,volume_index;u32 topology,payload_bytes;s32 dma_buf_fd;u64 epoch;};
static int flame_cal_topology_rate_valid(int i){return i==0||i==48000;}
"""
runner=r"""
static void jobs(int acdb,int fedai) {
 struct snd_pcm_substream pcm={.fedai=fedai},other={.fedai=fedai};
 struct flame_audio_owner_session s={.accepting=1,.guard_generation=7,.media_guard_generation=7,.guard={7,1},.media_fedai=fedai,.media_runtime=&pcm,.media_ticket={123}};
 struct flame_audio_owner o={.session=&s,.lock=&s,.card=&s};
 struct fm_profile p={acdb}; struct flame_core_global_ack ticket={123};
 vol_calls=vol_error=profile_error=ticket_error=0;
 assert(flame_audio_owner_media_rx_acdb_locked(&o,7)==-EAGAIN);
 assert(flame_audio_owner_pcm_ack_locked(&o,&other,fedai,&p,&ticket)==-ESTALE);
 ticket.token++;assert(flame_audio_owner_pcm_ack_locked(&o,&pcm,fedai,&p,&ticket)==-ESTALE);ticket.token--;
 profile_error=-EPROTO;assert(flame_audio_owner_pcm_ack_locked(&o,&pcm,fedai,&p,&ticket)==-EPROTO);assert(!s.pcm_acked_acdb);
 profile_error=0;assert(!flame_audio_owner_pcm_ack_locked(&o,&pcm,fedai,&p,&ticket));
 assert(flame_audio_owner_pcm_ack_locked(&o,&pcm,fedai,&p,&ticket)==-ESTALE);
 assert(flame_audio_owner_media_rx_acdb_locked(&o,7)==acdb);
 assert(vol_calls==(acdb==514));vol_error=-EKEYREJECTED;assert(flame_audio_owner_media_rx_acdb_locked(&o,7)==(acdb==514?-EKEYREJECTED:513));vol_error=0;
 assert(flame_audio_owner_media_rx_acdb_locked(&o,8)==-ESTALE);
 s.media_guard_generation++;assert(flame_audio_owner_media_rx_acdb_locked(&o,7)==-ESTALE);s.media_guard_generation--;
 s.clean_standby=1;assert(flame_audio_owner_media_rx_acdb_locked(&o,7)==-ESTALE);s.clean_standby=0;
 s.media_retired=1;assert(flame_audio_owner_media_rx_acdb_locked(&o,7)==-ESTALE);s.media_retired=0;
 s.media_runtime=0; assert(flame_audio_owner_media_rx_acdb_locked(&o,7)==-ESTALE);s.media_runtime=&pcm;
 ticket_error=-ESTALE;assert(flame_audio_owner_media_rx_acdb_locked(&o,7)==-ESTALE);ticket_error=0;
 o.amp_fault=1;assert(flame_audio_owner_media_rx_acdb_locked(&o,7)==-ESTALE);o.amp_fault=0;
 s.guard.live=0;assert(flame_audio_owner_media_rx_acdb_locked(&o,7)==-ESTALE);
}
static void descriptors(int acdb,int app){
 struct {struct flame_audio_cal_base h;int meta[5];} raw={.h={.type=9,.fd=-1}};
 struct flame_media_cal_desc d={0};int *m=raw.meta;
 m[0]=0x10000aaa;m[1]=acdb;m[3]=app;
 assert(!flame_audio_cal_decode_media(&raw.h,&raw,52,&d));assert(d.acdb_id==acdb&&d.app_type==app&&d.sample_rate==0);
 assert(flame_audio_cal_decode_media(&raw.h,&raw,51,&d)==-EINVAL);
 m[1]=512;assert(flame_audio_cal_decode_media(&raw.h,&raw,52,&d)==-EINVAL);m[1]=acdb;m[2]=1;assert(flame_audio_cal_decode_media(&raw.h,&raw,52,&d)==-EINVAL);m[2]=0;
 raw.h.type=11;raw.h.fd=18;raw.h.extent=4164;m[0]=acdb;m[1]=0;m[2]=app;m[3]=48000;assert(!flame_audio_cal_decode_media(&raw.h,&raw,48,&d));assert(d.acdb_id==acdb&&d.payload_bytes==4164);
 m[0]=515;assert(flame_audio_cal_decode_media(&raw.h,&raw,48,&d)==-EINVAL);m[0]=acdb;
 raw.h.type=13;raw.h.fd=-1;raw.h.extent=0;m[0]=0x1000ffff;m[1]=app;assert(!flame_audio_cal_decode_media(&raw.h,&raw,40,&d));assert(d.acdb_id==0&&d.app_type==app);
 raw.h.type=15;raw.h.fd=18;raw.h.extent=536;m[0]=app;assert(!flame_audio_cal_decode_media(&raw.h,&raw,36,&d));assert(d.acdb_id==0&&d.app_type==app);
}
int main(void){for(int rx=513;rx<=514;rx++){jobs(rx,0);jobs(rx,4);descriptors(rx,69936);descriptors(rx,69940);}puts("real UAPI route/ASM-no-ID, stale owner, false ticket, no-output, bad-volume and guarded 513/514 checks PASS");return 0;}
"""
with tempfile.TemporaryDirectory() as t:
 path=Path(t);file=path/'test.c';file.write_text(header+re.search(r'static inline bool flame_afe_valid_id_path\(.*?\n}', (Q/'flame-cal-metadata.h').read_text(), re.S).group(0)+function('flame_audio_cal_decode_media',uapi)+function('flame_audio_owner_pcm_ack_locked',owner)+function('flame_audio_owner_media_rx_acdb_locked',owner)+runner)
 sp=subprocess.run(['cc','-Wall','-Werror',str(file),'-o',str(path/'t')],check=True);subprocess.run([str(path/'t')],check=True)
