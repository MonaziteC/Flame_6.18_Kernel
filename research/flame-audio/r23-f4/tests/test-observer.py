#!/usr/bin/env python3
"""Run the production observer functions with injected identity, lock and actual
read failures. The hardware register values are models; real I2C is not touched."""
from pathlib import Path
import sys,tempfile,subprocess,re
K=Path(sys.argv[1])
codec=(K/'sound/soc/codecs/cs35l36.c').read_text()
binder=(K/'sound/soc/qcom/flame-machine-binder.c').read_text()
def ex(s,m):
 i=s.index(m);j=s.index('{',i)+1;n=1
 while n:n+=(s[j]=='{')-(s[j]=='}');j+=1
 return s[i:j]
functions=[ex(codec,'static int cs35l36_flame_expect_locked('),
           ex(codec,'static int cs35l36_flame_observe_closed_locked('),
           ex(codec,'int cs35l36_flame_dapm_gate_observe_closed_locked('),
           ex(binder,'static int flame_normal_gate_identity('),
           ex(binder,'static int flame_normal_gate_ready('),
           ex(binder,'static int flame_machine_observe_muted_locked(')]
for f in (functions[1],functions[2],functions[-1]):
 for bad in ('regmap_write','close_locked(', 'revoke_locked(', 'publish_locked(', 'ready_locked(', 'flame_output_preflight(', 'flame_gate_fault =','request_generation =','active_acdb ='):
  assert bad not in f,(bad,f[:90])
reg=['CS35L36_ASP_RX1_SEL','CS35L36_AMP_OUT_MUTE','CS35L36_PWR_CTRL2','CS35L36_PWR_CTRL1','CS35L36_AMP_GAIN_CTRL','CS35L36_INT1_MASK','CS35L36_INT3_MASK','CS35L36_INT1_STATUS','CS35L36_INT3_STATUS']
defs=['CS35L36_PCM_RX_SEL_MASK','CS35L36_PCM_RX_SEL_ZERO','CS35L36_AMP_MUTE_MASK','CS35L36_GLOBAL_EN_MASK','CS35L36_TEMP_WARN','CS35L36_TEMP_ERR','CS35L36_BST_OVP_ERR','CS35L36_BST_DCM_UVP_ERR','CS35L36_BST_SHORT_ERR','CS35L36_AMP_SHORT_ERR','CS35L36_INT1_MASK_DEFAULT','CS35L36_INT3_MASK_DEFAULT']
h=(K/'sound/soc/codecs/cs35l36.h').read_text()
defines='\n'.join(re.search(r'^#define\s+'+name+r'\s+([^\n]+)',h,re.M).group(0) for name in defs)
defs2='\n'.join(re.search(r'^#define\s+'+name+r'\s+[^\n]+(?:\\\n[^\n]+)*',codec,re.M).group(0) for name in ['FLAME_SAFE_GAIN_MASK','FLAME_AMP_FAULT1','FLAME_AMP_FAULT3'])
# macro continuation is explicitly modelled with exact quoted expression as in source
assert '#define FLAME_AMP_FAULT1 (CS35L36_TEMP_WARN | CS35L36_TEMP_ERR | CS35L36_BST_OVP_ERR | \\\n			   CS35L36_BST_DCM_UVP_ERR | CS35L36_BST_SHORT_ERR)' in codec
defines+='\n#define FLAME_SAFE_GAIN_MASK (0x1fU << 5)\n#define FLAME_AMP_FAULT1 (CS35L36_TEMP_WARN | CS35L36_TEMP_ERR | CS35L36_BST_OVP_ERR | CS35L36_BST_DCM_UVP_ERR | CS35L36_BST_SHORT_ERR)\n#define FLAME_AMP_FAULT3 CS35L36_AMP_SHORT_ERR'
pre=r'''
#include <stdio.h>
#include <stdbool.h>
#include <stdint.h>
#include <string.h>
#include <errno.h>
#include <assert.h>
typedef uint64_t u64;
#define BIT(n) (1u<<(n))
#define SINGLE_DEPTH_NESTING 1
enum {''' + ','.join(reg) + r''',MAX_REG};
''' + defines + r'''
struct mutex {bool held;int rank;};
static int lockrank=1,io_reads,preflight_calls,pair_error,view_error,pair_swapped,tests;
#define lockdep_assert_held(l) do{assert((l)->held);}while(0)
static void lock(struct mutex *m){assert(!m->held&&m->rank==lockrank+1);lockrank++;m->held=true;}
static void unlock(struct mutex*m){assert(m->held&&m->rank==lockrank);lockrank--;m->held=false;}
#define mutex_lock(l) lock(l)
#define mutex_lock_nested(l,n) lock(l)
#define mutex_unlock(l) unlock(l)
struct regmap{struct mutex*mutex;unsigned reg[MAX_REG];int fail;};
static int regmap_read_bypassed(struct regmap*x,unsigned r,unsigned *v){assert(x->mutex->held&&lockrank==3&&r<MAX_REG);io_reads++;if((int)r==x->fail)return -EREMOTEIO;*v=x->reg[r];return 0;}
struct device{bool registered;};
struct snd_soc_card{struct device*dev;};
struct snd_soc_component{int n;};
struct cs35l36_flame_dapm_gate;
struct cs35l36_private{bool flame_component_live,flame_gate_fault,testkey_lock_fault;struct mutex flame_gate_lock;struct regmap*regmap;struct cs35l36_flame_dapm_gate*flame_dapm_gate;};
struct cs35l36_flame_dapm_gate{
 struct mutex*owner_lock;struct snd_soc_card*card;struct snd_soc_component*top,*bottom;struct cs35l36_private*t,*b;u64 request_generation;int request_acdb,active_acdb;bool requested_top,requested_bottom,dead;
};
struct flame_audio_provider_view{void*core,*afe,*afe_dai_dev;u64 binding_epoch;};
struct flame_machine_normal_gate{struct device*dev;struct snd_soc_card*card;struct flame_audio_provider_view view;struct snd_soc_component*top,*bottom;bool acquired,bound,disconnected;};
struct flame_audio_owner{void*binding_ref;};
struct flame_machine_gate_ops{int unused;};
static struct flame_machine_gate_ops flame_normal_gate_ops,other_gate;
struct machine{u64 guard_generation,normal_retire_generation;bool epoch_bound,normal_retire_complete,normal_retire_pending;void*core,*afe;};
struct flame_machine_binding{struct mutex*lock;struct flame_audio_owner*owner;bool normal_providers,gate_held,gate_bound,card_registered;struct flame_machine_gate_ops*gate_ops;struct snd_soc_card*card;struct snd_soc_component*top,*bottom;struct cs35l36_flame_dapm_gate*dapm_gate;struct machine machine;void*pair,*gate_ctx;};
static struct mutex owner_lock={.held=true,.rank=1};
static struct device dev={.registered=true};
static struct snd_soc_card card={.dev=&dev};
static struct snd_soc_component top,bottom;
static struct regmap rt,rb;
static struct cs35l36_private t,b;
static struct cs35l36_flame_dapm_gate gate;
static struct flame_machine_binding bind;
static struct flame_audio_owner own,foreign;
static struct flame_machine_normal_gate actual;
static struct flame_audio_provider_view view;
static bool device_is_registered(const struct device* d){return d->registered;}
static int cs35l36_flame_pair(struct snd_soc_card*c,struct snd_soc_component*x,struct snd_soc_component*y,struct cs35l36_private**out1,struct cs35l36_private**out2){
 assert(owner_lock.held&&lockrank==1);
 if(pair_error)return pair_error;
 if(c!=&card||x!=&top||y!=&bottom)return -ENODEV;
 *out1=pair_swapped?&b:&t;*out2=pair_swapped?&t:&b;return 0;
}
static int cs35l36_flame_output_preflight(struct snd_soc_card*c,struct snd_soc_component*x,struct snd_soc_component*y){assert(c==&card&&x==&top&&y==&bottom);preflight_calls++;return 0;}
static int flame_audio_provider_pair_view_locked(void*p,struct flame_audio_provider_view*v){assert(owner_lock.held&&lockrank==1&&p==&view);if(view_error)return view_error;*v=view;return 0;}
'''
body=r'''
static void init(void){
 io_reads=preflight_calls=pair_error=view_error=pair_swapped=0;lockrank=1;owner_lock.held=true;dev.registered=true;
 rt=(struct regmap){.reg={[CS35L36_ASP_RX1_SEL]=CS35L36_PCM_RX_SEL_ZERO,[CS35L36_AMP_OUT_MUTE]=CS35L36_AMP_MUTE_MASK,[CS35L36_INT1_MASK]=CS35L36_INT1_MASK_DEFAULT,[CS35L36_INT3_MASK]=CS35L36_INT3_MASK_DEFAULT},.mutex=&t.flame_gate_lock,.fail=-1};
 rb=rt;rb.mutex=&b.flame_gate_lock;
 t=(struct cs35l36_private){.flame_component_live=true,.flame_gate_lock={.rank=2},.regmap=&rt,.flame_dapm_gate=&gate};
 b=(struct cs35l36_private){.flame_component_live=true,.flame_gate_lock={.rank=3},.regmap=&rb,.flame_dapm_gate=&gate};
 gate=(struct cs35l36_flame_dapm_gate){.owner_lock=&owner_lock,.card=&card,.top=&top,.bottom=&bottom,.t=&t,.b=&b};
 own.binding_ref=&bind;foreign.binding_ref=&bind;
 view=(struct flame_audio_provider_view){.core=&t,.afe=&b,.afe_dai_dev=&gate,.binding_epoch=9};
 actual=(struct flame_machine_normal_gate){.dev=&dev,.card=&card,.top=&top,.bottom=&bottom,.acquired=true,.bound=true,.view=view};
 bind=(struct flame_machine_binding){.lock=&owner_lock,.owner=&own,.normal_providers=true,.gate_held=true,.gate_bound=true,.card_registered=true,.gate_ops=&flame_normal_gate_ops,.card=&card,.top=&top,.bottom=&bottom,.dapm_gate=&gate,.machine={.guard_generation=17,.normal_retire_generation=17,.normal_retire_complete=true,.core=view.core,.afe=view.afe},.pair=&view,.gate_ctx=&actual};
}
static void run(struct flame_audio_owner*o,u64 g,int result,int reads){
 unsigned before1[MAX_REG],before2[MAX_REG];memcpy(before1,rt.reg,sizeof(before1));memcpy(before2,rb.reg,sizeof(before2));
 struct cs35l36_flame_dapm_gate gate0=gate;
 struct flame_machine_normal_gate actual0=actual;
 struct flame_machine_binding bind0=bind;
 bool fault1=t.flame_gate_fault,fault2=b.flame_gate_fault;
 assert(flame_machine_observe_muted_locked(o,g)==result);
 if(reads>=0)assert(io_reads==reads);
 assert(!memcmp(before1,rt.reg,sizeof(before1))&&!memcmp(before2,rb.reg,sizeof(before2))&&fault1==t.flame_gate_fault&&fault2==b.flame_gate_fault);
 assert(!memcmp(&gate0,&gate,sizeof(gate0))&&!memcmp(&actual0,&actual,sizeof(actual0))&&!memcmp(&bind0,&bind,sizeof(bind0)));
 assert(preflight_calls==0&&!t.flame_gate_lock.held&&!b.flame_gate_lock.held&&owner_lock.held&&lockrank==1);
 tests++;
}
#define FAIL(set,error,reads) do{init();set;run(&own,17,error,reads);}while(0)
int main(void){
 init();run(&own,17,0,18);
 init();run(NULL,17,-ESTALE,0);
 init();run(&foreign,17,-ESTALE,0);
 init();run(&own,0,-ESTALE,0);
 init();run(&own,18,-ESTALE,0);
 FAIL(bind.normal_providers=false,-ESTALE,0);
 FAIL(bind.gate_ops=&other_gate,-ESTALE,0);
 FAIL(bind.gate_held=false,-ESTALE,0);
 FAIL(bind.gate_bound=false,-ESTALE,0);
 FAIL(bind.card_registered=false,-ESTALE,0);
 FAIL(bind.card=NULL,-ESTALE,0);
 FAIL(bind.top=NULL,-ESTALE,0);
 FAIL(bind.bottom=NULL,-ESTALE,0);
 FAIL(bind.dapm_gate=NULL,-ESTALE,0);
 FAIL(bind.machine.epoch_bound=true,-ESTALE,0);
 FAIL(bind.machine.normal_retire_complete=false,-ESTALE,0);
 FAIL(bind.machine.normal_retire_pending=true,-ESTALE,0);
 FAIL(bind.machine.normal_retire_generation=16,-ESTALE,0);
 FAIL(view_error=-EIO,-EIO,0);
 FAIL(bind.machine.core=&own,-ESTALE,0);
 FAIL(bind.machine.afe=&own,-ESTALE,0);
 FAIL(bind.gate_ctx=NULL,-ESTALE,0);
 FAIL(actual.acquired=false,-ESTALE,0);
 FAIL(actual.bound=false,-ESTALE,0);
 FAIL(actual.disconnected=true,-ESTALE,0);
 FAIL(dev.registered=false,-ESTALE,0);
 FAIL(actual.view.core=&own,-ESTALE,0);
 FAIL(actual.view.afe=&own,-ESTALE,0);
 FAIL(actual.view.afe_dai_dev=&own,-ESTALE,0);
 FAIL(actual.view.binding_epoch=0,-ESTALE,0);
 FAIL(actual.top=&bottom,-ESTALE,0);
 FAIL(actual.bottom=&top,-ESTALE,0);
 FAIL(gate.dead=true,-ESTALE,0);
 FAIL(gate.requested_top=true,-ESTALE,0);
 FAIL(gate.requested_bottom=true,-ESTALE,0);
 FAIL(gate.request_generation=17,-ESTALE,0);
 FAIL(gate.request_acdb=513,-ESTALE,0);
 FAIL(gate.active_acdb=514,-ESTALE,0);
 FAIL(pair_error=-ENODEV,-ENODEV,0);
 FAIL(pair_swapped=1,-EXDEV,0);
 FAIL(gate.t=&b,-EXDEV,0);
 FAIL(gate.b=&t,-EXDEV,0);
 FAIL(t.flame_dapm_gate=NULL,-ESTALE,0);
 FAIL(b.flame_dapm_gate=NULL,-ESTALE,0);
 FAIL(t.flame_component_live=false,-ENODEV,9);
 FAIL(b.flame_component_live=false,-ENODEV,9);
 FAIL(t.flame_gate_fault=true,-EIO,9);
 FAIL(b.flame_gate_fault=true,-EIO,9);
 FAIL(t.testkey_lock_fault=true,-EIO,9);
 FAIL(b.testkey_lock_fault=true,-EIO,9);
 for(int i=0;i<MAX_REG;i++){
  init();rt.fail=i;run(&own,17,-EREMOTEIO,i+1+9);
  init();rb.fail=i;run(&own,17,-EREMOTEIO,i+1+9);
 }
 unsigned mismatch[5]={CS35L36_PCM_RX_SEL_ZERO==0?CS35L36_PCM_RX_SEL_MASK:0,0,1,CS35L36_GLOBAL_EN_MASK,FLAME_SAFE_GAIN_MASK};
 for(int i=0;i<5;i++){
  init();rt.reg[i]=mismatch[i];run(&own,17,-EIO,i+1+9);
  init();rb.reg[i]=mismatch[i];run(&own,17,-EIO,i+1+9);
 }
 unsigned must_not_mask1=FLAME_AMP_FAULT1&~CS35L36_INT1_MASK_DEFAULT,must_not_mask3=FLAME_AMP_FAULT3&~CS35L36_INT3_MASK_DEFAULT;
 assert(must_not_mask1&&must_not_mask3);
 FAIL(rt.reg[CS35L36_INT1_MASK]|=must_not_mask1,-EIO,18);
 FAIL(rb.reg[CS35L36_INT3_MASK]|=must_not_mask3,-EIO,18);
 FAIL(rt.reg[CS35L36_INT1_STATUS]|=must_not_mask1,-EIO,18);
 FAIL(rb.reg[CS35L36_INT3_STATUS]|=must_not_mask3,-EIO,18);
 init();assert(flame_normal_gate_ready(&actual,&view)==0&&preflight_calls==1);
 init();actual.disconnected=true;assert(flame_normal_gate_ready(&actual,&view)==-ESTALE&&preflight_calls==0);
 printf("PASS %d actual strict standby observer cases: no physical writes, no gate mutation, exact owner+pair+fault/off/gain; both peers read and failed I2C never qualifies. Generic active ready unchanged.\n",tests);
}
'''
with tempfile.TemporaryDirectory() as d:
 p=Path(d)/'t.c';p.write_text(pre+'\n'.join(functions)+'\n'+body);exe=Path(d)/'t'
 subprocess.run(['cc','-std=gnu11','-Wall','-Werror','-O2','-fsanitize=undefined','-fno-sanitize-recover=all',str(p),'-o',str(exe)],check=True)
 subprocess.run([str(exe)],check=True)
