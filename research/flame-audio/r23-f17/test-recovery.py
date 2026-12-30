"""Run actual patched setup recovery with stubbed hardware and kernel services."""
from pathlib import Path
import subprocess,tempfile,sys
s=(Path(sys.argv[1])/'sound/soc/qcom/qdsp6/flame-audio-owner.c').read_text()
a=s.rindex('static int flame_owner_pre_unmute_recover_locked(')
fn=s[a:s.index('\n}',a)+2]
src=r'''
#include <errno.h>
#include <stdbool.h>
#include <string.h>
#include <assert.h>
#include <stdio.h>
#define U64_MAX (~0ULL)
#define FLAME_CORE_ACK_HAL_V3 1
#define FLAME_CIRRUS_PORTS 2
struct snd_soc_card {int active;};
struct snd_soc_dai {int busy;};
struct flame_audio_provider_view {int core,afe;};
struct flame_core_global_ack {int kind;};
struct qcom_flame_vi_machine {
 void *owner,*card,*lock,*guard,*afe_lease,*global_lease;
 int graph_ready,epoch_bound,close_error,tx_open,normal_rx_open,normal_rx_substream;
 int muted_rx_cookie,muted_rx_start_attempted,core,afe,service_epoch,dsp_epoch;
 unsigned long long guard_generation;
 int (*observe_aborted_locked)(void*,unsigned long long);
};
struct flame_audio_owner {
 struct qcom_flame_vi_machine *machine;void *lock,*card;
 int output_fault,amp_fault,gate_runtime,cirrus_port_selected,cirrus_enable_requested;
 unsigned long long last_guard_epoch,last_dsp_epoch;
};
struct flame_audio_owner_session {
 struct {int live; unsigned long long generation;} guard;
 unsigned long long guard_generation;
 int clean_standby,media_runtime,media_retired,media_guard_generation,session_epoch;
 int cirrus_attempted,global,dsp_epoch,accepting,factory[2];
 struct {struct {int attempted,in_use;} slot[2];} afe;
 struct {int topology_common_acked,snapshot;} route[2];
 struct {int state,attempted;} format;
};
static struct snd_soc_dai ports[2];
static int bad_hw,retired,authorized,ticket_valid;
static int observe(void *ctx,unsigned long long gen){return bad_hw?-EIO:0;}
#define lockdep_assert_held(x)
#define snd_soc_dpcm_mutex_assert_held(x)
#define flame_owner_same_hal_locked(o,s) authorized
#define q6afe_instance_id_pcm_active(c) ((c)->active)
#define flame_owner_view_locked(o,s,v) ((v)->core=1,(v)->afe=1,0)
#define flame_fixed_global_ticket(a,b,c,d,e,t) ((t)->kind=ticket_valid,0)
#define flame_owner_dai_locked(o,i) (&ports[i])
#define q6afe_tdm_dai_matches_apr(d,a) 1
#define q6afe_tdm_dai_is_quiescent(d) (!(d)->busy)
#define q6afe_flame_dai_group_idle(d) (!(d)->busy)
#define flame_audio_owner_port_quiescent_locked(o,type) 0
#define flame_afe_lease_end_format_quiescent(a,b,c,d) 0
#define q6afe_instance_id_end_quiescent(a) 0
#define q6afe_instance_id_abort_unsent(a) 0
#define flame_owner_forget_sources_locked(o,s) retired++
#define flame_cirrus_config_release(a)
#define flame_cirrus_guard_begin(g,p) ((g)->live=1,*(p)=++(g)->generation,0)
#define dev_info(...)
'''+fn+r'''
int main(void){
 for(int i=0;i<22;i++){
 struct snd_soc_card c={0};
 struct qcom_flame_vi_machine m={.graph_ready=1,.card=&c,.observe_aborted_locked=observe};
 struct flame_audio_owner o={.machine=&m,.card=&c,.last_guard_epoch=7};
 struct flame_audio_owner_session s={.guard.generation=7,.guard_generation=7,.accepting=1};
 m.owner=&o;retired=bad_hw=ports[0].busy=ports[1].busy=0;authorized=ticket_valid=1;
 switch(i){
 case 0:break;
 case 1:s.media_runtime=1;break;
 case 2:s.guard.live=1;break;
 case 3:o.amp_fault=1;break;
 case 4:o.output_fault=1;break;
 case 5:bad_hw=1;break;
 case 6:authorized=0;break;
 case 7:ticket_valid=0;break;
 case 8:m.epoch_bound=1;break;
 case 9:s.afe.slot[0].attempted=1;break;
 case 10:ports[1].busy=1;break;
 case 11:s.cirrus_attempted=1;break;
 case 12:m.close_error=1;break;
 case 13:c.active=1;break;
 case 14:m.guard_generation=7;break;
 case 15:o.last_guard_epoch=8;break;
 case 16:s.media_guard_generation=7;break;
 case 17:s.clean_standby=1;break;
 case 18:s.route[0].topology_common_acked=1;break;
 case 19:case 20:case 21:
  m.guard_generation=7;m.guard=&s.guard;m.afe_lease=&s.afe;m.global_lease=&s.global;
  m.core=m.afe=1;
  s.route[0].topology_common_acked=s.afe.slot[0].attempted=1;
  s.afe.slot[0].in_use=s.route[0].snapshot=1;
  if(i==20)s.afe.slot[1].attempted=1;
  if(i==21)bad_hw=1;
  break;
 }
 int r=flame_owner_pre_unmute_recover_locked(&o,&s,&c);
 if(!i||i==19)assert(!r && s.guard.live && o.last_guard_epoch==8 && retired==1);
 else assert(r<0 && !retired && s.guard_generation==7);
 }
 puts("PASS setup recovery, 2 eligible and 20 rejection cases (stubbed provider, hardware and lease operations)");
}
'''
with tempfile.TemporaryDirectory() as d:
 exe=Path(d)/'test'
 subprocess.run(['cc','-x','c','-','-o',exe],input=src,text=True,check=True)
 subprocess.run([exe],check=True)
