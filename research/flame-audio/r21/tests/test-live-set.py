from pathlib import Path
from tempfile import TemporaryDirectory
import subprocess as sp,sys
D=Path(__file__).parent
src=Path(sys.argv[1]) if len(sys.argv)>1 else D/'b/sound/soc/qcom/qdsp6/flame-audio-owner.c'
s=src.read_text();a=s.index('static int flame_owner_set_media(');b=s.index('\n}',a)+2
h=r"""
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <errno.h>
#include <assert.h>
typedef unsigned int u32;typedef unsigned char u8;
struct flame_audio_provider_view {void *core,*afe;};struct snd_soc_card{void*dev;};struct flame_core_global_ack {int id;};
struct flame_audio_owner {struct snd_soc_card*card;void*lock;struct{int lock;}endpoint;};
struct fm_profile {int adm_top,asm_top;u8 adm_data[4164],asm_data[536];};struct flame_owner_media {struct fm_profile *profile;u32 ready;};
struct flame_audio_owner_session{struct flame_owner_media media[4];u32 asm_ready[2];struct {int requested;} format;int global,session_epoch;void*media_runtime;int media_fedai;unsigned pcm_acked_acdb;};
struct flame_media_cal_desc {int app_type, acdb_id,type,path,kind,slot,dma_buf_fd,sample_rate,topology,epoch;u32 payload_bytes;};
struct flame_audio_cal_registration {int type,number;const void *object;};
enum {FLAME_ADM_TOPOLOGY=9,FLAME_ADM_AUDPROC=11,FLAME_ADM_AUDVOL=12,FLAME_ASM_TOPOLOGY=13,FLAME_ASM_AUDSTRM=15,FLAME_MEDIA_CAL_TOPOLOGY_METADATA=1,FLAME_MEDIA_CAL_BUFFER_METADATA=2,
FL_MEDIA_ADM_TOPOLOGY=1, FL_MEDIA_ADM_DATA=2,FL_MEDIA_ASM_TOPOLOGY=4,FL_MEDIA_ASM_DATA=8,FM_ADM_N=4164,FM_ASM_N=536,MSM_FRONTEND_DAI_MULTIMEDIA1=0,MSM_FRONTEND_DAI_MULTIMEDIA5=4};
#define CONFIG_SND_SOC_QDSP6_FLAME_AVCS_V3_FACTORY 1
/* Type-12 ingress has its own live-code suite. Never report a stub success. */
#define flame_owner_set_empty_volume(...) (-EOPNOTSUPP)
#define dev_info(...) ((void)0)
#define snd_soc_dpcm_mutex_lock(x) ((void)0)
#define snd_soc_dpcm_mutex_unlock(x) ((void)0)
#define mutex_lock(x) ((void)0)
#define mutex_unlock(x) ((void)0)
#define lockdep_assert_held(x) ((void)0)
#define READ_ONCE(x) (x)
#define flame_owner_view_locked(...) (0)
#define flame_owner_playback_epoch_locked(...) (0)
#define flame_fixed_global_ticket(first,who,epoch,core,afe,global) ((void)(global),(void)(core),0)
#define flame_owner_format_locked(...) (0)
#define flame_cal_topology_rate_valid(r) ((r)==0||(r)==48000)
static int flame_owner_media_load(struct flame_owner_media*m,int mode,u32 rx) {return m->profile ?0:-EINVAL;}
static int flame_owner_media_reg(struct flame_audio_owner_session*s,const struct flame_audio_cal_registration*r,bool adopt){return r&&r->object?0:-ESTALE;}
static int flame_owner_media_copy(const void*ptr,const u8*buf,size_t bytes){return memcmp(ptr,buf,bytes)?-EKEYREJECTED:0;}
"""
t=r"""
int main(void) {
 struct fm_profile p[4]={0};struct snd_soc_card c;struct flame_audio_owner owner={.card=&c};
 struct flame_audio_owner_session s={.format={1}};struct flame_media_cal_desc d={.app_type=69936,.acdb_id=514,.type=11,.dma_buf_fd=-1,.slot=0,.kind=2,.sample_rate=48000,.payload_bytes=4164};
 struct flame_audio_cal_registration r={.type=11,.number=0};int checks=0;
 u8 copy[4164];for(int i=0;i<4;i++){s.media[i].profile=&p[i];memset(p[i].adm_data,0x22+i,4164);p[i].adm_top=20+i;p[i].asm_top=19;}
 memcpy(copy,p[2].adm_data,sizeof(copy));r.object=copy;
 assert(!flame_owner_set_media(&owner,&s,&d,&r));assert(s.media[2].ready==2&&!s.media[0].ready);checks++;
 d.kind=1;d.type=9;d.payload_bytes=0;d.topology=22;
 assert(!flame_owner_set_media(&owner,&s,&d,0)&&s.media[2].ready==3);checks++;
 d.type=13;d.acdb_id=0;d.topology=19;assert(!flame_owner_set_media(&owner,&s,&d,0)&&s.asm_ready[0]==4);checks++;
 d.kind=2;d.type=15;d.payload_bytes=536;r.type=15;r.object=p[0].asm_data;
 assert(!flame_owner_set_media(&owner,&s,&d,&r)&&s.asm_ready[0]==12);checks++;
 s.media_runtime=&c;s.media_fedai=4;s.pcm_acked_acdb=514;
 d.kind=1;d.type=9;d.acdb_id=514;d.payload_bytes=0;d.topology=22;
 assert(!flame_owner_set_media(&owner,&s,&d,0)&&s.media[2].ready==3);checks++;
 d.topology=99;assert(flame_owner_set_media(&owner,&s,&d,0)==-EKEYREJECTED&&s.media[2].ready==3);checks++;
 d.topology=20;d.acdb_id=513;assert(!flame_owner_set_media(&owner,&s,&d,0)&&s.media[0].ready==1&&s.media[2].ready==3);checks++;
 d.topology=99;assert(flame_owner_set_media(&owner,&s,&d,0)==-EKEYREJECTED&&!s.media[0].ready&&s.media[2].ready==3);checks++;
 d.type=11;d.acdb_id=514;d.kind=2;d.payload_bytes=4164;r.type=11;r.object=copy;
 assert(!flame_owner_set_media(&owner,&s,&d,&r)&&s.media[2].ready==3);checks++;
 copy[2999]^=1;assert(flame_owner_set_media(&owner,&s,&d,&r)==-EKEYREJECTED&&s.media[2].ready==3);checks++;
 d.app_type=69940;r.object=p[3].adm_data;assert(!flame_owner_set_media(&owner,&s,&d,&r)&&s.media[3].ready==2&&s.media[2].ready==3);checks++;
 d.app_type=69936;d.kind=2;d.type=15;d.acdb_id=0;d.payload_bytes=536;r.type=15;r.object=copy;
 assert(flame_owner_set_media(&owner,&s,&d,&r)==-EKEYREJECTED&&s.asm_ready[0]==12);checks++;
 d.acdb_id=514;assert(flame_owner_set_media(&owner,&s,&d,&r)==-EINVAL&&s.asm_ready[0]==12);checks++;
 printf("actual source: %d live equal/rejected/cross-app/independent-route/ASM checks PASS\n",checks);return 0;
}
"""
with TemporaryDirectory() as tmp:
 x=Path(tmp);(x/'t.c').write_text(h+s[a:b]+t);sp.run(['cc','-Wall','-Werror',str(x/'t.c'),'-o',str(x/'t')],check=True);sp.run([str(x/'t')],check=True)
