"""Exercise the compiled driver source's port retirement logic, mock hardware only."""
from pathlib import Path
import sys,subprocess,tempfile
root=Path(sys.argv[1])/'sound/soc/qcom/qdsp6'
def function(name,source='flame-audio-owner.c'):
 s=(root/source).read_text()
 i=s.index(name+'(');a=s.rindex('\n',0,i)+1
 return s[a:s.index('\n}',i)+2]+'\n'
src=r'''
#include <assert.h>
#include <errno.h>
#include <stdint.h>
#include <stdbool.h>
#include <stdio.h>
typedef uint64_t u64;
enum flame_cal_type { FLAME_AFE_COMMON_RX=16, FLAME_AFE_COMMON_TX=17 };
struct flame_afe_lease_session {struct {bool attempted,in_use;int acdb_id,payload_bytes;}slot[2]; u64 dsp_epoch;};
struct flame_audio_owner_session {
 struct flame_afe_lease_session afe;
 struct {void *snapshot;bool topology_common_acked;} route[2];
 u64 binding_epoch,dsp_epoch,session_epoch;
 void *owner;
};
struct snd_soc_dai {bool busy;};
struct flame_audio_provider_view {u64 binding_epoch;};
struct machine {int close_error;};
struct flame_audio_owner {struct flame_audio_owner_session *session;struct machine *machine;int output_fault;};
static struct snd_soc_dai ports[2];
static int releases;
#define flame_afe_lease_owner_check(a,b,c,d) 0
#define flame_afe_lease_index(t) flame_owner_index(t)
#define flame_afe_inline_release(ptr) do{assert(ptr);releases++;}while(0)
#define lockdep_assert_held(l)
#define flame_owner_view_locked(o,s,v) ((v)->binding_epoch=1,0)
#define flame_owner_dai_locked(o,i) (&ports[i])
#define q6afe_tdm_dai_matches_apr(d,a) 1
#define q6afe_tdm_dai_is_quiescent(d) (!(d)->busy)
#define q6afe_flame_dai_group_idle(d) (!(d)->busy)
'''
src+=function('flame_owner_index')
for f in ['flame_afe_lease_abort_unsent','flame_afe_lease_end_set_quiescent']:
 src+=function(f,'flame-afe-lease.c')
src+=function('flame_owner_abort_cached_locked')+function('flame_audio_owner_port_quiescent_locked')
src+='''
int main(void){
 struct machine m={0};
 struct flame_audio_owner_session s={.binding_epoch=1};
 struct flame_audio_owner o={.session=&s,.machine=&m};
 s.owner=&o;
 for(int j=1;j<=100;j++){
  s.dsp_epoch=s.afe.dsp_epoch=j;
  for(int i=0;i<2;i++){
   int t=16+i;
   assert(!s.afe.slot[i].in_use&&!s.afe.slot[i].attempted&&!s.route[i].snapshot);
   s.route[i].snapshot=&s;s.afe.slot[i].in_use=true;
   s.afe.slot[i].attempted=(!i||j%2);
   if(s.afe.slot[i].attempted){
    assert(flame_audio_owner_port_quiescent_locked(&o,t)==-EBUSY);
    assert(s.afe.slot[i].in_use&&s.route[i].snapshot);
    s.route[i].topology_common_acked=true;
   }
   ports[i].busy=1;assert(flame_audio_owner_port_quiescent_locked(&o,t)==-EBUSY);
   ports[i].busy=0;s.dsp_epoch++;
   assert(flame_audio_owner_port_quiescent_locked(&o,t)==-ESTALE);
   s.dsp_epoch--;
   assert(!flame_audio_owner_port_quiescent_locked(&o,t));
   assert(!flame_audio_owner_port_quiescent_locked(&o,t));
   assert(!s.afe.slot[i].in_use&&!s.afe.slot[i].attempted&&!s.route[i].snapshot);
  }
 }
 assert(releases==200);
 puts("PASS 100 consecutive simulated RX/TX lease cycles, blocked unknown/busy/stale, 200 unique releases");
}
'''
with tempfile.TemporaryDirectory() as d:
 exe=Path(d)/'test'
 subprocess.run(['cc','-x','c','-','-o',exe],input=src,text=True,check=True)
 subprocess.run([exe],check=True)
