from pathlib import Path
import subprocess, re, tempfile, sys
assert len(sys.argv)==2
base=Path(sys.argv[1]).resolve();src=(base/'sound/soc/qcom/flame-vi-machine.c').read_text(); asm=(base/'sound/soc/qcom/qdsp6/q6asm.c').read_text();dai=(base/'sound/soc/qcom/qdsp6/q6asm-dai.c').read_text()
retire=src[src.index('static int flame_vi_muted_rx_retire_locked'):src.index('int qcom_flame_vi_machine_bind_locked')]
shutdown=src[src.index('static int flame_vi_tx_hw_free'):src.index('static const struct snd_soc_ops flame_vi_tx_ops')]
clear=asm[asm.index('int q6asm_flame_clear_normal_profile'):asm.index('int q6asm_flame_set')]
runstop=asm[asm.index('static void flame_asm_normal_run_stop'):asm.index('/* DSP documented WRITE_DONE_V2')]
header=r'''
#include <stdbool.h>
#include <stdint.h>
#include <errno.h>
#include <assert.h>
#include <stdio.h>
#include <string.h>
typedef uint64_t u64;
#define lockdep_assert_held(l) assert(*(l))
#define mutex_lock(l) do { assert(!*(l));*(l)=1; } while(0)
#define mutex_unlock(l) do { assert(*(l));*(l)=0; } while(0)
#define dev_err_ratelimited(...) do {} while(0)
#define READ_ONCE(x) (x)
#define spin_lock_irqsave(l,f) do{mutex_lock(l);(f)=0;}while(0)
#define spin_unlock_irqrestore(l,f) do {(void)(f);mutex_unlock(l);}while(0)
#define test_bit(b,p) (!!(*(p)&(1UL<<(b))))
#define FLAME_AFE_COMMON_RX 0
#define FLAME_AFE_COMMON_TX 1
struct guard {u64 generation;bool live;};
struct snd_soc_dai {int id;};
struct snd_soc_pcm_runtime {struct snd_soc_dai *cpu;};
struct snd_pcm_substream {void *m;};
struct ops {int(*hw_free)(struct snd_pcm_substream*);void (*shutdown)(struct snd_pcm_substream*);};
struct card {int dev;};
struct qcom_flame_vi_machine {
 int *lock;void *owner,*afe,*core;struct card *card;struct snd_soc_pcm_runtime *rx,*tx;struct snd_pcm_substream *normal_rx_substream;struct guard *guard;struct ops *tdm_ops;
 bool epoch_bound,graph_ready,tx_open,normal_rx_open,muted_rx_start_attempted,normal_retire_pending,normal_retire_complete;u64 guard_generation,normal_retire_generation,muted_rx_cookie;int close_error;
 int(*confirm_muted_locked)(void*,u64);int(*close_output_locked)(void*,u64);
};
struct fm_profile {int id;};
struct q6asm {unsigned long quarantined;bool disconnected;};
struct audio_client {int cmd_lock,lock,session;const struct fm_profile *normal_media;bool pending,run_failed,run_live,run_pending,run_terminal,write_pending;int run_result;struct {void *buf;} port[2];struct q6asm *q6asm;};
static int close_ret,stop_ret,group_ret,epoch_ret,guard_ret,match[2],idle[2],quiescent[2],borrowed,port_ret[2],confirm_ret,owner_ret,free_ret;
static int close_calls,stop_calls,group_calls,port_calls,confirm_calls,owner_calls,free_calls,shutdown_calls;
static struct snd_soc_dai *snd_soc_rtd_to_cpu(struct snd_soc_pcm_runtime *r,int i){assert(r && i==0);return r->cpu;}
static int q6afe_flame_dai_muted_rx_stop(struct snd_soc_dai*d,struct qcom_flame_vi_machine *m,u64 cookie){assert(d->id==0 && cookie==m->muted_rx_cookie && *m->lock);stop_calls++;return stop_ret;}
static int q6afe_flame_dai_muted_rx_group(struct snd_soc_dai*d,struct qcom_flame_vi_machine*m,bool claim,u64 *cookie){assert(d->id==0 && !claim && cookie==&m->muted_rx_cookie && *m->lock);group_calls++;if(!group_ret)*cookie=0;return group_ret;}
static int flame_vi_epoch_check(struct qcom_flame_vi_machine*m,bool req){assert(*m->lock&&req);return epoch_ret;}
static int flame_cirrus_guard_playback_check(struct guard*g,u64 gen){assert(g);return !g->live||g->generation!=gen?-ESTALE:guard_ret;}
static void flame_cirrus_guard_invalidate(struct guard*g){g->live=false;}
static int q6afe_tdm_dai_matches_apr(struct snd_soc_dai*d,void*a){return a&&match[d->id];}
static int q6afe_tdm_dai_is_quiescent(struct snd_soc_dai*d){return quiescent[d->id];}
static int q6afe_flame_dai_group_idle(struct snd_soc_dai*d){return idle[d->id];}
static int q6afe_flame_dai_normal_rx_borrowed(struct snd_soc_dai*d,struct qcom_flame_vi_machine*m){assert(d->id==0&&*m->lock);return borrowed;}
static int flame_audio_owner_port_quiescent_locked(void*o,int type){assert(o && type>=0&&type<2);port_calls++;return port_ret[type];}
static struct qcom_flame_vi_machine *flame_vi_from_tx(struct snd_pcm_substream*s){return s->m;}
static int test_close(void *o,u64 x){assert(o&&x);close_calls++;return close_ret;}
static int test_confirm(void *o,u64 x){assert(o&&x);confirm_calls++;return confirm_ret;}
static int test_free(struct snd_pcm_substream*s){assert(s->m);free_calls++;return free_ret;}
static void test_shutdown(struct snd_pcm_substream*s){assert(s->m);shutdown_calls++;}
static int qcom_flame_vi_machine_retired_locked(struct qcom_flame_vi_machine*m,u64 gen);
static int flame_audio_owner_clean_standby_locked(void*o,u64 gen){owner_calls++;return owner_ret?:qcom_flame_vi_machine_retired_locked(o,gen);}
'''
# definition not static: actual external function needs matching declaration
header=header.replace('static int qcom_flame_vi_machine_retired_locked(', 'int qcom_flame_vi_machine_retired_locked(')
main=r'''
static struct qcom_flame_vi_machine m;static struct guard g;static int l;static struct card c;static struct ops op={test_free,test_shutdown};static struct snd_soc_dai d[2]={{0},{1}};static struct snd_soc_pcm_runtime r[2]={{&d[0]},{&d[1]}};static struct snd_pcm_substream ss={&m};static int cases;
static void reset(void){memset(&m,0,sizeof(m));l=0;g=(struct guard){.generation=10,.live=true};m.lock=&l;m.owner=&m;m.afe=&m;m.core=&m;m.card=&c;m.rx=&r[0];m.tx=&r[1];m.guard=&g;m.tdm_ops=&op;m.guard_generation=10;m.graph_ready=m.epoch_bound=m.tx_open=m.muted_rx_start_attempted=true;m.muted_rx_cookie=5;m.confirm_muted_locked=test_confirm;m.close_output_locked=test_close;close_ret=stop_ret=group_ret=epoch_ret=guard_ret=borrowed=confirm_ret=owner_ret=free_ret=0;for(int i=0;i<2;i++){match[i]=idle[i]=quiescent[i]=1;port_ret[i]=0;}close_calls=stop_calls=group_calls=port_calls=confirm_calls=owner_calls=free_calls=shutdown_calls=0;}
static int stop(void){int ret;mutex_lock(&l);ret=flame_vi_normal_stop_locked(&m);mutex_unlock(&l);return ret;}
static int revoke(u64 gen){int ret;mutex_lock(&l);ret=qcom_flame_vi_machine_revoke_locked(&m,gen);mutex_unlock(&l);return ret;}
static int proof(u64 gen){int ret;mutex_lock(&l);ret=qcom_flame_vi_machine_retired_locked(&m,gen);mutex_unlock(&l);return ret;}
static void check(bool condition){cases++;assert(condition);}
int main(void){
 reset();check(stop()==0&&m.normal_retire_pending&&!m.normal_retire_complete&&!g.live);check(stop()==0&&stop_calls==1&&group_calls==1&&close_calls==1);check(proof(10)==-ESTALE);check(flame_vi_tx_hw_free(&ss)==0&&free_calls==1&&m.normal_retire_pending);flame_vi_tx_shutdown(&ss);check(m.normal_retire_complete&&!m.normal_retire_pending&&!m.tx_open&&port_calls==2&&owner_calls==1&&confirm_calls==1&&shutdown_calls==1);check(proof(10)==0&&confirm_calls==2);check(proof(9)==-ESTALE);check(revoke(9)==-ESTALE&&m.normal_retire_complete);check(revoke(10)==0&&!m.normal_retire_complete&&proof(10)==-ESTALE);
 for(int i=0;i<6;i++){reset();switch(i){case 0:m.normal_rx_open=true;break;case 1:m.normal_rx_substream=&ss;break;case 2:m.tx_open=false;break;case 3:m.muted_rx_start_attempted=false;break;case 4:epoch_ret=-ESTALE;break;case 5:guard_ret=-EAGAIN;break;}stop();check(!m.normal_retire_pending&&!m.normal_retire_complete&&!g.live);}
 for(int i=0;i<4;i++){reset();switch(i){case 0:close_ret=-EIO;break;case 1:stop_ret=-ETIMEDOUT;break;case 2:group_ret=-EBUSY;break;case 3:close_ret=1;break;}check(stop()<0&&!m.normal_retire_pending&&!m.normal_retire_complete&&!g.live&&m.close_error);}
 reset();check(revoke(10)==0&&!m.normal_retire_pending&&!m.normal_retire_complete);flame_vi_tx_shutdown(&ss);check(owner_calls==0);
 reset();stop();revoke(10);flame_vi_tx_shutdown(&ss);check(owner_calls==0&&!m.normal_retire_complete);
 reset();stop();free_ret=-EIO;check(flame_vi_tx_hw_free(&ss)<0&&!m.normal_retire_pending&&!m.normal_retire_complete&&m.close_error);flame_vi_tx_shutdown(&ss);check(owner_calls==0);
 for(int i=0;i<2;i++){reset();stop();idle[i]=0;flame_vi_tx_shutdown(&ss);check(!m.normal_retire_complete&&m.tx_open&&owner_calls==0&&shutdown_calls==0);}
 for(int i=0;i<2;i++){reset();stop();port_ret[i]=-EBUSY;flame_vi_tx_shutdown(&ss);check(!m.normal_retire_complete&&!m.normal_retire_pending&&m.close_error&&owner_calls==0);}
 for(int i=0;i<7;i++){reset();stop();switch(i){case 0:match[0]=0;break;case 1:match[1]=0;break;case 2:quiescent[0]=0;break;case 3:quiescent[1]=0;break;case 4:borrowed=1;break;case 5:confirm_ret=-EIO;break;case 6:owner_ret=-ESTALE;break;}flame_vi_tx_shutdown(&ss);check(!m.normal_retire_complete&&m.close_error&&owner_calls==1);}
 reset();stop();flame_vi_tx_shutdown(&ss);borrowed=1;check(proof(10)==-EBUSY);borrowed=0;confirm_ret=-EIO;check(proof(10)==-EIO);confirm_ret=0;g.live=true;check(proof(10)==-ESTALE);
 struct fm_profile p={1},bad={2};struct q6asm q={0};struct audio_client a={.q6asm=&q,.normal_media=&p,.session=1};
 check(q6asm_flame_clear_normal_profile(&a,&bad)==-EBUSY&&a.normal_media==&p);check(q6asm_flame_clear_normal_profile(&a,&p)==0&&!a.normal_media);
 for(int i=0;i<9;i++){memset(&a,0,sizeof(a));memset(&q,0,sizeof(q));a.normal_media=&p;a.q6asm=&q;a.session=1;switch(i){case 0:a.pending=true;break;case 1:a.port[0].buf=&a;break;case 2:a.port[1].buf=&a;break;case 3:q.quarantined=2;break;case 4:q.disconnected=true;break;case 5:a.run_failed=true;break;case 6:a.run_live=true;break;case 7:a.run_pending=true;break;case 8:a.write_pending=true;break;}check(q6asm_flame_clear_normal_profile(&a,&p)<0&&a.normal_media==&p);}
 memset(&a,0,sizeof(a));a.q6asm=&q;a.normal_media=&p;a.run_pending=true;flame_asm_normal_run_stop(&a);check(a.run_failed&&!a.run_pending&&!a.run_live);a.run_failed=false;a.run_pending=true;a.run_terminal=true;a.run_result=-EIO;flame_asm_normal_run_stop(&a);check(a.run_failed);a.run_failed=false;a.run_pending=false;a.run_terminal=true;a.run_result=0;a.run_live=true;a.write_pending=true;flame_asm_normal_run_stop(&a);check(!a.run_failed&&!a.run_live&&!a.write_pending);
 printf("actual production machine/ASM clean-standby fault cases passed: %d\n",cases);
}
'''
# verify original normal media teardown/claim call ordering, not a surrogate implementation.
r=dai[dai.index('static int flame_pcm_retire'):dai.index('/* Actual normal ALSA FE playback')]; seq=['CMD_CLOSE','q6asm_unmap_memory_regions','q6routing_flame_stream_close','READ_ONCE(prtd->flame_transport_error)','q6asm_flame_clear_normal_profile','flame_audio_owner_media_retire_locked','q6asm_flame_normal_disable_callback','prtd->flame_owner = NULL'];assert [r.index(x) for x in seq]==sorted(r.index(x) for x in seq)
a=dai[dai.index('static int flame_pcm_prepare'):dai.index('static int q6asm_dai_prepare')];seq=['flame_audio_owner_media_claim_locked','q6asm_flame_bind_normal_profile','flame_audio_owner_media_abort_unsent_locked','prtd->flame_owner = o'];assert [a.index(x) for x in seq]==sorted(a.index(x) for x in seq)
with tempfile.TemporaryDirectory() as td:
 p=Path(td)/'test.c';p.write_text(header+retire+shutdown+clear+runstop+main);exe=Path(td)/'test';subprocess.run(['gcc','-std=gnu11','-Wall','-Wextra','-Werror','-fsanitize=undefined','-g',str(p),'-o',str(exe)],check=True);subprocess.run([str(exe)],check=True)
print('actual normal media retained ownership / callback ordering assertions passed')
