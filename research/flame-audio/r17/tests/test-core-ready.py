from pathlib import Path
import subprocess,sys,tempfile
ack=Path(sys.argv[1]);scratch=tempfile.TemporaryDirectory(prefix='flame-core-ready-');p=Path(scratch.name);s=(ack/'sound/soc/qcom/qdsp6/flame-audio-owner.c').read_text();l=(ack/'sound/soc/qcom/qdsp6/flame-fixed-global-lease.c').read_text()
actual=l[l.index('static bool flame_global_same'):l.index('int flame_fixed_global_open')]
actual+=l[l.index('int flame_fixed_global_ticket('):l.index('int flame_fixed_global_close_known(')]
actual+=s[s.index('static bool flame_owner_same_hal_locked'):s.index('static void flame_owner_forget_sources_locked')]
actual+=s[s.index('static int flame_owner_view_locked'):s.index('static struct snd_soc_dai *flame_owner_dai_locked')]
actual+=s[s.index('static int flame_native_core_ready_get'):s.index('static void flame_sp_ctl_free')]
pre=r'''
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <errno.h>
typedef uint64_t u64;typedef uint32_t u32;
#define FLAME_CORE_ACK_LEGACY 0
#define FLAME_CORE_ACK_HAL_V3 1
#define FL_V3_AUTH_FACTORY 1
#define FL_V3_AUTH_HAL_TYPE39 2
#define FLAME_TOPOLOGY_INSTANCE_V3 3
#define FLAME_GLOBAL_V3_FIXED_BYTES 4060
#define FL_V3_COVERAGE 0xf
#define FLAME_GLOBAL_EMPTY 0
#define FLAME_GLOBAL_ALLOCATED 1
#define FLAME_GLOBAL_ACKED 3
#define FLAME_GLOBAL_ACKED_RELEASED 4
#define FLAME_GLOBAL_UNKNOWN 5
struct mutex{bool locked;};struct cred{int _;};struct pid{int _;};struct q6core{int _;};struct apr_device{int _;};struct device{int _;};struct flame_audio_provider_pair{int _;};struct flame_core_cal_dma{int _;};struct qcom_flame_vi_machine{int _;};
struct flame_avcs_v3_identity{const struct q6core*core;const struct apr_device*afe;const void*source_owner,*dma_owner;u64 owner_epoch,binding_epoch,dsp_generation;int authority;};
struct flame_avcs_v3_ack{struct flame_avcs_v3_identity id;u32 map_token,register_token,unmap_token,variant,bytes,coverage;};
struct flame_core_global_ack{int kind;const struct q6core*core;const struct apr_device*afe;const struct device*router;u32 transaction;struct flame_avcs_v3_ack v3;};
struct flame_fixed_global_lease{struct mutex*lock;const void*owner;u64 epoch;bool accepting;int stage;struct flame_core_global_ack ticket;};
struct flame_audio_provider_view{struct q6core*core;const struct apr_device*afe;u64 binding_epoch;};
struct flame_audio_owner;
struct flame_audio_owner_session{struct flame_audio_owner*owner;struct flame_audio_provider_pair*pair;bool accepting;const struct cred*producer_cred;struct pid*producer_tgid;u64 session_epoch,binding_epoch;struct flame_fixed_global_lease global;};
struct flame_audio_owner{struct mutex*lock;struct flame_audio_owner_session*session;bool machine_live;struct qcom_flame_vi_machine*machine;struct flame_audio_provider_pair*pair;struct flame_core_cal_dma*cal_dma;};
struct snd_kcontrol{void*chip;};struct snd_ctl_elem_value{struct{struct{long value[1];}integer;}value;};
static struct cred real_cred,other_cred;static struct pid real_pid,other_pid;static struct mutex lock;static struct flame_audio_provider_pair pair,other_pair;static struct q6core core,other_core;static struct apr_device afe,other_afe;static struct flame_core_cal_dma dma,other_dma;static struct qcom_flame_vi_machine machine;static struct flame_audio_owner owner,other_owner;static struct flame_audio_owner_session session;
static struct flame_audio_provider_view live_view;static const struct cred*who;static struct pid*pid;static bool normal;static int view_error,peer_error;static unsigned peer_calls,view_calls;
#define current ((void*)1)
static const struct cred*current_cred(void){return who;}
static struct pid*task_tgid(void*x){assert(x==current);return pid;}
static int flame_audio_cal_normal_cred(const struct cred*c){return normal&&c?0:-EACCES;}
static void mutex_lock(struct mutex*m){assert(m&&!m->locked);m->locked=true;}
static void mutex_unlock(struct mutex*m){assert(m&&m->locked);m->locked=false;}
#define lockdep_assert_held(m) assert((m)->locked)
static void*snd_kcontrol_chip(struct snd_kcontrol*k){return k->chip;}
static int flame_audio_provider_pair_view_locked(struct flame_audio_provider_pair*p,struct flame_audio_provider_view*v){assert(lock.locked&&p==&pair);view_calls++;if(view_error)return view_error;*v=live_view;return 0;}
/* Mock only the existing peer's genuine acknowledged result, not a real
 * hardware/transport call. The production lease/getter must propagate it. */
static int q6core_flame_global_ack_check(struct q6core*c,const struct apr_device*a,const struct flame_core_global_ack*t){assert(lock.locked&&c==&core&&a==&afe&&t);peer_calls++;return peer_error;}
#define pr_info_ratelimited(...) do{}while(0)
'''
post=r'''
static unsigned cases;
static void reset(void){
 assert(!lock.locked);who=&real_cred;pid=&real_pid;normal=true;view_error=peer_error=0;peer_calls=view_calls=0;
 owner=(struct flame_audio_owner){&lock,&session,true,&machine,&pair,&dma};
 session=(struct flame_audio_owner_session){.owner=&owner,.pair=&pair,.accepting=true,.producer_cred=&real_cred,.producer_tgid=&real_pid,.session_epoch=3,.binding_epoch=4,.global={.lock=&lock,.owner=&owner,.epoch=3,.accepting=true,.stage=FLAME_GLOBAL_ACKED}};
 live_view=(struct flame_audio_provider_view){&core,&afe,4};
 session.global.ticket=(struct flame_core_global_ack){.kind=FLAME_CORE_ACK_HAL_V3,.core=&core,.afe=&afe,.transaction=12,.v3={.id={.core=&core,.afe=&afe,.source_owner=&session.global,.dma_owner=&dma,.owner_epoch=3,.binding_epoch=4,.dsp_generation=5,.authority=FL_V3_AUTH_HAL_TYPE39},.map_token=11,.register_token=12,.unmap_token=13,.variant=FLAME_TOPOLOGY_INSTANCE_V3,.bytes=4060,.coverage=0xf}};
}
static void expect(void*chip,int ret,unsigned peer){struct snd_kcontrol k={chip};struct snd_ctl_elem_value u={.value.integer.value={1}};assert(flame_native_core_ready_get(&k,&u)==ret);assert(u.value.integer.value[0]==(ret==0));assert(peer_calls==peer&&!lock.locked);cases++;}
int main(void){
 reset();expect(&owner,0,1);reset();session.global.stage=FLAME_GLOBAL_ACKED_RELEASED;expect(&owner,0,1);
 reset();expect(0,-ENODEV,0);reset();owner.lock=0;expect(&owner,-ENODEV,0);reset();normal=false;expect(&owner,-EACCES,0);
 reset();owner.session=0;expect(&owner,-EACCES,0);reset();who=&other_cred;expect(&owner,-EACCES,0);reset();pid=&other_pid;expect(&owner,-EACCES,0);reset();session.accepting=false;expect(&owner,-EACCES,0);reset();session.producer_cred=0;expect(&owner,-EACCES,0);reset();session.producer_tgid=0;expect(&owner,-EACCES,0);
 reset();owner.machine_live=false;expect(&owner,-ENODEV,0);reset();owner.machine=0;expect(&owner,-ENODEV,0);reset();owner.cal_dma=0;expect(&owner,-ENODEV,0);reset();session.owner=&other_owner;expect(&owner,-ESTALE,0);reset();session.pair=&other_pair;expect(&owner,-ESTALE,0);reset();view_error=-ENODEV;expect(&owner,-ENODEV,0);reset();live_view.binding_epoch=9;expect(&owner,-ESTALE,0);
 reset();session.global.lock=0;expect(&owner,-ESTALE,0);reset();session.global.owner=&other_owner;expect(&owner,-ESTALE,0);reset();session.global.epoch=9;expect(&owner,-ESTALE,0);reset();session.global.accepting=false;expect(&owner,-ESTALE,0);reset();session.global.stage=FLAME_GLOBAL_EMPTY;expect(&owner,-EAGAIN,0);reset();session.global.stage=FLAME_GLOBAL_ALLOCATED;expect(&owner,-EAGAIN,0);reset();session.global.stage=FLAME_GLOBAL_UNKNOWN;expect(&owner,-EAGAIN,0);
 reset();session.global.ticket.kind=FLAME_CORE_ACK_LEGACY;expect(&owner,-ESTALE,0);assert(session.global.stage==FLAME_GLOBAL_UNKNOWN);reset();session.global.ticket.v3.id.authority=FL_V3_AUTH_FACTORY;expect(&owner,-ESTALE,0);assert(session.global.stage==FLAME_GLOBAL_UNKNOWN);reset();session.global.ticket.v3.id.source_owner=&other_owner;expect(&owner,-ESTALE,0);reset();session.global.ticket.v3.id.owner_epoch=9;expect(&owner,-ESTALE,0);
 reset();peer_error=-ESTALE;expect(&owner,-ESTALE,1);assert(session.global.stage==FLAME_GLOBAL_UNKNOWN);reset();peer_error=-ETIMEDOUT;expect(&owner,-ETIMEDOUT,1);
 reset();session.global.ticket.core=&other_core;expect(&owner,-ESTALE,1);reset();session.global.ticket.afe=&other_afe;expect(&owner,-ESTALE,1);reset();session.global.ticket.v3.id.core=&other_core;expect(&owner,-ESTALE,1);reset();session.global.ticket.v3.id.afe=&other_afe;expect(&owner,-ESTALE,1);reset();session.global.ticket.v3.id.dma_owner=&other_dma;expect(&owner,-ESTALE,1);reset();session.global.ticket.v3.id.binding_epoch=9;expect(&owner,-ESTALE,1);reset();session.global.ticket.v3.variant=2;expect(&owner,-ESTALE,1);reset();session.global.ticket.v3.bytes=1304;expect(&owner,-ESTALE,1);reset();session.global.ticket.v3.coverage=0xb;expect(&owner,-ESTALE,1);
 printf("Actual normal HAL owner/lease/getter: %u cases PASS, no read ready with absent/old/factory/unknown/wrong proof; no DSP API in getter\n",cases);return 0;}
'''
f=p/'test-core-ready.c';f.write_text(pre+actual+post);exe=p/'test-core-ready'
getter=s[s.index('static int flame_native_core_ready_get'):s.index('static void flame_sp_ctl_free')]
assert not any(x in getter for x in ['q6core_flame_v3_register','apr_send_pkt','flame_core_cal_dma_arm_remote','flame_owner_close_output_locked','snd_soc_dai'])
control=s[s.index('.name = "Flame Native CORE V3 Ready"'):s.index('};\nint flame_audio_owner_add_spk_controls',s.index('.name = "Flame Native CORE V3 Ready"'))]; assert '.access = SNDRV_CTL_ELEM_ACCESS_READ' in control and '.put' not in control
subprocess.run(['cc','-std=gnu11','-O2','-g','-Wall','-Wextra','-Werror','-Wno-unused-parameter','-fsanitize=undefined','-fno-sanitize-recover=all',str(f),'-o',str(exe)],check=True);subprocess.run([str(exe)],check=True)
