#!/usr/bin/env python3
"""Extract and execute production owner admission/retirement functions.
Mocks only external hardware/ALSA/CORE providers; no remote sends or devices."""
from pathlib import Path
import subprocess, sys, re, tempfile
assert len(sys.argv)==2
base=Path(sys.argv[1]).resolve()/'sound/soc/qcom/qdsp6'
src=base/'flame-audio-owner.c'
s=src.read_text()

def body(name):
    # Locate the definition, not the static forward declaration.
    matches=list(re.finditer(r'(?m)^(?:static\s+)?(?:bool|int)\s+'+name+r'\(',s))
    for m in matches:
        start=m.start(); brace=s.find('{',start);semi=s.find(';',start)
        if semi>=0 and semi<brace: continue
        depth=0
        for i in range(brace,len(s)):
            if s[i]=='{':depth+=1
            elif s[i]=='}':
                depth-=1
                if depth==0:return s[start:i+1]
    raise ValueError(name)

def structure(path,name):
    t=path.read_text()
    start=re.search(r'(?m)^struct '+name+r'\s*\{',t).start()
    return t[start:t.index('};',start)+2]

funcs=['flame_owner_media_ticket_equal','flame_owner_current_media_ticket_locked',
       'flame_owner_media_runtime_matches','flame_audio_owner_media_claim_locked','flame_owner_media_end_locked',
       'flame_audio_owner_media_abort_unsent_locked','flame_audio_owner_media_retire_locked',
       'flame_owner_standby_quiescent_locked','flame_audio_owner_clean_standby_locked',
       'flame_owner_playback_epoch_locked']
pre=f'''#include <assert.h>
#include <stdio.h>
#include <string.h>
#include <stdint.h>
#include <stdbool.h>
#include <stdlib.h>
#include <errno.h>
#include "{base/'flame-cirrus-guard.h'}"
#define U64_MAX UINT64_MAX
#define FLAME_GLOBAL_V3_FIXED_BYTES 4060
#define FL_V3_COVERAGE 0x0f
#define MSM_FRONTEND_DAI_MULTIMEDIA5 4
#define MSM_FRONTEND_DAI_MULTIMEDIA1 0
#define FLAME_TOPOLOGY_INSTANCE_V3 1
enum flame_core_global_ack_kind {{ FLAME_CORE_ACK_LEGACY=0,FLAME_CORE_ACK_HAL_V3=1 }};
enum flame_avcs_v3_authority {{ FL_V3_AUTH_FACTORY=1,FL_V3_AUTH_HAL_TYPE39=2 }};
'''+structure(base/'flame-avcs-v3-transaction.h','flame_avcs_v3_identity')+'\n'+structure(base/'flame-avcs-v3-transaction.h','flame_avcs_v3_ack')+'\n'+structure(base/'flame-global-topology.h','flame_core_global_ack')+'''
struct snd_soc_card { int *dev; };
#define SNDRV_PCM_STREAM_PLAYBACK 0
struct snd_soc_dai_link { int id; };
struct snd_soc_pcm_runtime { struct snd_soc_card *card; void *pcm; struct snd_soc_dai_link *dai_link; };
struct snd_pcm_substream { int stream; void *pcm; struct snd_soc_pcm_runtime *rtd; };
static struct snd_soc_pcm_runtime *snd_soc_substream_to_rtd(struct snd_pcm_substream *s){return s->rtd;}
struct q6afe_instance_id_state { int dummy; };
struct q6afe_instance_id_lease { struct q6afe_instance_id_state *state; bool requested, attempted; };
struct flame_afe_lease_slot { bool in_use,attempted; };
struct flame_afe_lease_session { struct flame_afe_lease_slot slot[2]; struct q6afe_instance_id_lease *format; };
struct flame_fixed_global_lease { int active; };
struct flame_audio_owner_route { void *snapshot; bool topology_common_acked, have_topology; };
struct flame_cirrus_cached_config { void *fw; u64 ticket; };
struct flame_audio_owner_session {
 struct flame_fixed_global_lease global;
 struct flame_afe_lease_session afe;
 struct q6afe_instance_id_lease format;
 struct flame_cirrus_guard guard;
 struct flame_audio_owner_route route[2];
 struct flame_cirrus_cached_config factory[2];
 struct snd_pcm_substream *media_runtime;
 int media_fedai;
 u64 media_guard_generation,guard_generation,dsp_epoch,session_epoch;
 struct flame_core_global_ack media_ticket;
 bool media_retired,clean_standby,accepting,cirrus_attempted,case_valid;
 unsigned int media_ready[2];
};
struct qcom_flame_vi_machine {
 bool graph_ready,epoch_bound,tx_open,normal_rx_open,muted_rx_start_attempted;
 int close_error; u64 muted_rx_cookie,service_epoch,dsp_epoch,guard_generation;
 void *owner,*lock; struct snd_soc_card *card;
 struct flame_cirrus_guard *guard; struct flame_afe_lease_session *afe_lease;
 struct flame_fixed_global_lease *global_lease;
 struct q6core *core; const struct apr_device *afe;
 struct snd_pcm_substream *normal_rx_substream;
 struct flame_core_global_ack global_ticket;
};
struct flame_audio_owner {
 void *lock,*cal_dma; struct snd_soc_card *card;
 struct qcom_flame_vi_machine *machine;
 struct flame_audio_owner_session *session;
 struct q6afe_instance_id_state *format_state;
 bool amp_fault,output_fault,cirrus_port_selected,cirrus_enable_requested;
 u64 last_guard_epoch,last_dsp_epoch;
};
struct flame_audio_provider_view { struct q6core *core; const struct apr_device *afe;u64 binding_epoch; };
static struct flame_audio_provider_view v;
static struct flame_core_global_ack real;
static int provider_errno,ticket_errno,retire_errno,afe_epoch_errno,afe_end_errno,fmt_end_errno;
static bool same_hal,pcm_active,matched[2],quiet[2],idle[2];
static unsigned int revalidate_count,retire_checks,forget_count,release_count,afe_end_count,fmt_end_count,logs;
static int lock,coreptr,afeptr,dmaptr,routerptr;
static int daiids[2];
static void *lock_expected;
#define lockdep_assert_held(p) assert((p)==lock_expected)
#define snd_soc_dpcm_mutex_assert_held(x) assert(x)
#define dev_info(...) do { logs++; } while(0)
static int flame_owner_view_locked(struct flame_audio_owner *o,struct flame_audio_owner_session *s,
                                    struct flame_audio_provider_view *out) {
 assert(s==o->session);
 if(provider_errno||!s->accepting)return provider_errno?:-ESTALE;
 *out=v;return 0;
}
static int flame_fixed_global_ticket(struct flame_fixed_global_lease *g, struct flame_audio_owner *o,
    u64 e,struct q6core *c,const struct apr_device *a, struct flame_core_global_ack *out) {
 assert(g==&o->session->global && e==o->session->session_epoch && c==v.core && a==v.afe);
 revalidate_count++;
 if(ticket_errno)return ticket_errno;
 *out=real;return 0;
}
static int *flame_owner_dai_locked(struct flame_audio_owner *o,int i) {
 (void)o;assert(i>=0&&i<2);return &daiids[i];
}
static bool q6afe_tdm_dai_matches_apr(int *d,const struct apr_device *a) {
 assert(a==v.afe);return matched[d-daiids];
}
static bool q6afe_tdm_dai_is_quiescent(int *d) {return quiet[d-daiids];}
static bool q6afe_flame_dai_group_idle(int *d) {return idle[d-daiids];}
static int flame_afe_lease_check_epoch(struct flame_afe_lease_session *l,struct flame_audio_owner *o,u64 e,u64 d) {
 assert(l==&o->session->afe&&e==o->session->session_epoch&&d==o->session->dsp_epoch);return afe_epoch_errno;
}
static int qcom_flame_vi_machine_retired_locked(struct qcom_flame_vi_machine *m,u64 g) {
 assert(m->guard_generation==g&&!m->epoch_bound);retire_checks++;return retire_errno;
}
static bool flame_owner_same_hal_locked(struct flame_audio_owner *o, struct flame_audio_owner_session *s) {
 return same_hal&&s&&s==o->session&&s->accepting;
}
static bool q6afe_instance_id_pcm_active(struct snd_soc_card *card) {assert(card);return pcm_active;}
static int flame_afe_lease_end_format_quiescent(struct flame_afe_lease_session *l,struct flame_audio_owner *o,u64 e,u64 d) {
 assert(l==&o->session->afe&&e==o->session->session_epoch&&d==o->session->dsp_epoch);
 afe_end_count++; if(afe_end_errno)return afe_end_errno;l->format=NULL;return 0;
}
static int q6afe_instance_id_end_quiescent(struct q6afe_instance_id_lease *l) {
 assert(l->state&&l->attempted);fmt_end_count++;if(fmt_end_errno)return fmt_end_errno;l->state=NULL;l->attempted=false;return 0;
}
static void flame_owner_forget_sources_locked(struct flame_audio_owner *o,struct flame_audio_owner_session *s) {
 assert(o->session==s);forget_count++;s->case_valid=false;s->media_ready[0]=s->media_ready[1]=0;
}
static void flame_cirrus_config_release(struct flame_cirrus_cached_config *c) {release_count++;memset(c,0,sizeof(*c));}
'''
post='''
static struct flame_audio_owner o;
static struct flame_audio_owner_session s;
static struct qcom_flame_vi_machine m;
static struct snd_soc_card card,othercard;
static struct snd_pcm_substream runtime,other_runtime;
static int pcmmock;
static struct snd_soc_dai_link link={.id=4};
static struct snd_soc_pcm_runtime rtd={.card=&card,.pcm=&pcmmock,.dai_link=&link};
static struct q6afe_instance_id_state format;
static int fakeptr;
static unsigned int tests;
static void fixture(void) {
 memset(&o,0,sizeof(o));memset(&s,0,sizeof(s));memset(&m,0,sizeof(m));
 provider_errno=ticket_errno=retire_errno=afe_epoch_errno=afe_end_errno=fmt_end_errno=0;
 runtime=(struct snd_pcm_substream){.stream=0,.pcm=&pcmmock,.rtd=&rtd};other_runtime=runtime;link.id=4;rtd.card=&card;
 same_hal=true;pcm_active=false;matched[0]=matched[1]=quiet[0]=quiet[1]=idle[0]=idle[1]=true;
 revalidate_count=retire_checks=forget_count=release_count=afe_end_count=fmt_end_count=logs=0;
 o.lock=lock_expected=&lock;o.card=&card;o.machine=&m;o.session=&s;o.format_state=&format;o.cal_dma=&dmaptr;
 o.last_guard_epoch=41;o.last_dsp_epoch=52;o.cirrus_port_selected=o.cirrus_enable_requested=true;
 s.session_epoch=63;s.guard_generation=41;s.dsp_epoch=52;s.accepting=true;s.case_valid=true;s.cirrus_attempted=true;
 s.guard=(struct flame_cirrus_guard){.live=true,.generation=41,.calibration_valid=true,.feedback_pcm_active=true,.feedback_dsp_active=true};
 for(int i=0;i<2;i++){
  s.guard.port[i]=(struct flame_cirrus_guard_port){.topology_acked=true,.config_planned=true,.protection_acked=true,.final_usecase_acked=true,.config_total=256,.config_acked=256};
  s.media_ready[i]=15;s.route[i].have_topology=true;s.factory[i].fw=&fakeptr;s.factory[i].ticket=41;
 }
 s.format=(struct q6afe_instance_id_lease){.state=&format,.requested=true,.attempted=true};
 s.afe.format=&s.format;
 v=(struct flame_audio_provider_view){.core=(void*)&coreptr,.afe=(void*)&afeptr,.binding_epoch=74};
 real=(struct flame_core_global_ack){.kind=FLAME_CORE_ACK_HAL_V3,.core=v.core,.afe=v.afe,.router=(const void*)&routerptr,.transaction=22,
 .v3={.id={.core=v.core,.afe=v.afe,.source_owner=&s.global,.dma_owner=o.cal_dma,.owner_epoch=63,.binding_epoch=74,.dsp_generation=85,.authority=FL_V3_AUTH_HAL_TYPE39},
 .map_token=21,.register_token=22,.unmap_token=23,.variant=1,.bytes=4060,.coverage=15}};
 m=(struct qcom_flame_vi_machine){.graph_ready=true,.epoch_bound=true,.guard=&s.guard,.afe_lease=&s.afe,.global_lease=&s.global,
 .owner=&o,.card=&card,.lock=&lock,.core=v.core,.afe=v.afe,.service_epoch=63,.dsp_epoch=52,.guard_generation=41,.global_ticket=real};
}
static void completed(void) {
 fixture();
 assert(!flame_audio_owner_media_claim_locked(&o,&runtime,4,&real));
 assert(!flame_audio_owner_media_retire_locked(&o,&runtime,4,&real));
 assert(s.media_runtime==NULL&&s.media_retired&&s.media_guard_generation==41);
 flame_cirrus_guard_invalidate(&s.guard);m.epoch_bound=false;
}
static void marked(void){completed();assert(!flame_audio_owner_clean_standby_locked(&o,41));}
#define FAIL_PRE(mut) do { completed(); mut; u64 prior=s.guard.generation;bool live=s.guard.live; assert(flame_audio_owner_clean_standby_locked(&o,41)<0);assert(!s.clean_standby&&s.guard.generation==prior&&s.guard.live==live&&!forget_count&&!release_count&&!afe_end_count&&!fmt_end_count);tests++; } while(0)
#define FAIL_NEXT(mut) do { marked(); mut; assert(flame_owner_playback_epoch_locked(&o,&s,&card)<0);assert(s.guard.generation==41&&!s.guard.live&&!forget_count&&!release_count&&!afe_end_count&&!fmt_end_count);tests++; } while(0)
int main(void){
 fixture();assert(!flame_owner_playback_epoch_locked(&o,&s,&card));assert(s.guard.live&&s.guard.generation==41&&!forget_count&&!release_count&&!afe_end_count);tests++;
 fixture();runtime.stream=1;assert(flame_audio_owner_media_claim_locked(&o,&runtime,4,&real)<0&&!s.media_runtime);tests++;
 fixture();rtd.card=&othercard;assert(flame_audio_owner_media_claim_locked(&o,&runtime,4,&real)<0&&!s.media_runtime);tests++;
 fixture();runtime.pcm=&fakeptr;assert(flame_audio_owner_media_claim_locked(&o,&runtime,4,&real)<0&&!s.media_runtime);tests++;
 fixture();assert(!flame_audio_owner_media_claim_locked(&o,&runtime,4,&real));assert(s.media_runtime==&runtime&&!s.media_retired);tests++;
 assert(flame_audio_owner_media_claim_locked(&o,&other_runtime,4,&real)<0);assert(s.media_runtime==&runtime);tests++;
 assert(flame_audio_owner_media_retire_locked(&o,&other_runtime,4,&real)<0);assert(s.media_runtime==&runtime);tests++;
 assert(flame_audio_owner_media_retire_locked(&o,&runtime,0,&real)<0);assert(s.media_runtime==&runtime);tests++;
 struct flame_core_global_ack bad=real;bad.v3.id.authority=FL_V3_AUTH_FACTORY;
 assert(flame_audio_owner_media_retire_locked(&o,&runtime,4,&bad)<0);assert(s.media_runtime==&runtime);tests++;
 assert(!flame_audio_owner_media_abort_unsent_locked(&o,&runtime,4,&real));assert(!s.media_runtime&&!s.media_retired);tests++;
 flame_cirrus_guard_invalidate(&s.guard);m.epoch_bound=false;assert(flame_audio_owner_clean_standby_locked(&o,41)<0);tests++;
 fixture();assert(!flame_audio_owner_media_claim_locked(&o,&runtime,4,&real));s.guard.port[0].protection_acked=false;
 assert(flame_audio_owner_media_retire_locked(&o,&runtime,4,&real)<0&&s.media_runtime==&runtime);tests++;
 fixture();bad=real;bad.v3.map_token++;assert(flame_audio_owner_media_claim_locked(&o,&runtime,4,&bad)<0&&!s.media_runtime);tests++;
 fixture();bad=real;bad.v3.coverage=7;assert(flame_audio_owner_media_claim_locked(&o,&runtime,4,&bad)<0&&!s.media_runtime);tests++;
 fixture();bad=real;bad.v3.id.dma_owner=&fakeptr;assert(flame_audio_owner_media_claim_locked(&o,&runtime,4,&bad)<0&&!s.media_runtime);tests++;
 FAIL_PRE(s.guard.live=true); FAIL_PRE(s.guard.generation=40); FAIL_PRE(s.guard_generation=40);
 FAIL_PRE(o.last_guard_epoch=40);FAIL_PRE(o.output_fault=true);FAIL_PRE(o.amp_fault=true);
 FAIL_PRE(s.media_runtime=&other_runtime);FAIL_PRE(s.media_retired=false);FAIL_PRE(s.media_guard_generation=40);
 FAIL_PRE(s.accepting=false);FAIL_PRE(provider_errno=-ESTALE);FAIL_PRE(o.machine=NULL);
 FAIL_PRE(m.graph_ready=false);FAIL_PRE(m.guard=NULL);FAIL_PRE(m.global_lease=NULL);FAIL_PRE(m.afe_lease=NULL);
 FAIL_PRE(m.owner=&fakeptr);FAIL_PRE(m.card=&othercard);FAIL_PRE(m.lock=&fakeptr);FAIL_PRE(m.core=NULL);FAIL_PRE(m.afe=NULL);
 FAIL_PRE(m.service_epoch++);FAIL_PRE(m.dsp_epoch++);FAIL_PRE(m.guard_generation++);FAIL_PRE(m.epoch_bound=true);
 FAIL_PRE(m.close_error=-EIO);FAIL_PRE(m.tx_open=true);FAIL_PRE(m.normal_rx_open=true);FAIL_PRE(m.normal_rx_substream=&runtime);
 FAIL_PRE(m.muted_rx_cookie=12);FAIL_PRE(m.muted_rx_start_attempted=true);
 FAIL_PRE(ticket_errno=-ESTALE);FAIL_PRE(m.global_ticket.v3.id.authority=FL_V3_AUTH_FACTORY);
 FAIL_PRE(m.global_ticket.v3.unmap_token++);FAIL_PRE(m.global_ticket.v3.id.owner_epoch++);
 FAIL_PRE(m.global_ticket.v3.id.binding_epoch++);FAIL_PRE(m.global_ticket.v3.id.dsp_generation++);
 FAIL_PRE(real.v3.id.dma_owner=&fakeptr);FAIL_PRE(real.v3.id.source_owner=&fakeptr);
 for(int i=0;i<2;i++){
  FAIL_PRE(s.route[i].snapshot=&fakeptr);FAIL_PRE(s.route[i].topology_common_acked=true);
  FAIL_PRE(s.afe.slot[i].in_use=true);FAIL_PRE(s.afe.slot[i].attempted=true);
  FAIL_PRE(matched[i]=false);FAIL_PRE(quiet[i]=false);FAIL_PRE(idle[i]=false);
 }
 FAIL_PRE(s.format.state=NULL);FAIL_PRE(s.format.requested=false);FAIL_PRE(s.format.attempted=false);
 FAIL_PRE(s.afe.format=NULL);FAIL_PRE(afe_epoch_errno=-ESTALE);FAIL_PRE(retire_errno=-EIO);
 completed();assert(flame_audio_owner_clean_standby_locked(&o,40)<0);tests++;
 marked();assert(flame_audio_owner_clean_standby_locked(&o,41)<0&&s.clean_standby);tests++;
 FAIL_NEXT(s.clean_standby=false);FAIL_NEXT(same_hal=false);FAIL_NEXT(pcm_active=true);
 FAIL_NEXT(provider_errno=-ESTALE);FAIL_NEXT(ticket_errno=-ESTALE);FAIL_NEXT(quiet[0]=false);
 FAIL_NEXT(m.muted_rx_cookie=1);FAIL_NEXT(retire_errno=-ESTALE);FAIL_NEXT(o.last_dsp_epoch=U64_MAX);
 marked();assert(flame_owner_playback_epoch_locked(&o,&s,&othercard)<0&&!forget_count);tests++;
 marked();afe_end_errno=-EIO;assert(flame_owner_playback_epoch_locked(&o,&s,&card)==-EIO&&!s.accepting&&!s.clean_standby&&!s.guard.live&&afe_end_count==1&&!fmt_end_count&&!forget_count);tests++;
 marked();fmt_end_errno=-EIO;assert(flame_owner_playback_epoch_locked(&o,&s,&card)==-EIO&&!s.accepting&&!s.clean_standby&&!s.guard.live&&afe_end_count==1&&fmt_end_count==1&&!forget_count);tests++;
 marked();assert(!flame_owner_playback_epoch_locked(&o,&s,&card));assert(s.guard.live&&s.guard.generation==42&&s.guard_generation==42&&o.last_guard_epoch==42&&s.session_epoch==63&&s.dsp_epoch==0&&!s.format.state&&!s.afe.format);
 assert(!s.clean_standby&&!s.media_retired&&!s.media_guard_generation&&!s.case_valid&&!s.cirrus_attempted&&!o.cirrus_port_selected&&!o.cirrus_enable_requested&&forget_count==1&&release_count==2&&afe_end_count==1&&fmt_end_count==1);
 assert(!s.route[0].have_topology&&!s.route[1].have_topology&&!s.factory[0].fw&&!s.factory[1].fw&&!s.media_ready[0]&&!s.media_ready[1]&&real.v3.register_token==22);
 assert(flame_cirrus_guard_playback_check(&s.guard,42)==-EAGAIN); assert(flame_cirrus_guard_check(&s.guard,41)<0);tests++;
 assert(flame_audio_owner_media_claim_locked(&o,&runtime,4,&real)<0);tests++;
 assert(flame_audio_owner_clean_standby_locked(&o,41)<0);tests++;
 assert(!flame_owner_playback_epoch_locked(&o,&s,&card)&&s.guard_generation==42&&forget_count==1);tests++;
 printf("standby tests PASS: %u production-function cases (hardware mocked, no remote)\\n",tests);
 return 0;
}
'''
with tempfile.TemporaryDirectory(prefix='flame-standby-test-') as td:
    p=Path(td)
    out=p/'test-standby.c';out.write_text(pre+'\n\n'.join(body(n) for n in funcs)+post)
    exe=p/'test-standby'
    subprocess.run(['cc','-std=gnu11','-Wall','-Wextra','-Werror','-fsanitize=undefined','-fno-sanitize-recover=all',str(out),'-o',str(exe)],check=True)
    subprocess.run([str(exe)],check=True)
