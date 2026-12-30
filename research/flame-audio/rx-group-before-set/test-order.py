#!/usr/bin/env python3
"""Compile the real machine functions against a fault-injecting model.
The DSP is simulated. Rejecting ungrouped SET is a hypothesis, not an observation of firmware internals.
Usage: python3 test-order.py path/to/common [baseline]
"""
import pathlib, sys, tempfile, subprocess
path = pathlib.Path(sys.argv[1]) / 'sound/soc/qcom'
s = (path/'flame-vi-machine.c').read_text()
def fn(src, name):
    i = src.index(name+'(')
    return src[src.rindex('\n',0,i)+1:src.index('\n}',i)+2]
body = '\n'.join(fn(s,x) for x in ('flame_vi_muted_rx_retire_locked',
        'qcom_flame_vi_afe_prepare_locked','flame_vi_muted_rx_begin_locked'))
base = len(sys.argv)>2 and sys.argv[2]=='baseline'
driver = r"""
#include <stdbool.h>
#include <errno.h>
#include <assert.h>
#include <stdio.h>
#define lockdep_assert_held(x) ((void)0)
#define snd_soc_rtd_to_cpu(r,n) (r)
#define FLAME_AFE_COMMON_RX 0
#define FLAME_AFE_COMMON_TX 1
struct snd_soc_dai { int id; } rx;
struct guard {bool calibration_valid;} g;
struct qcom_flame_vi_machine {
    struct snd_soc_dai *rx;
    struct guard *guard;
    void *owner,*normal_rx_substream;
    int guard_generation,muted_rx_cookie;
    bool tx_open,muted_rx_start_attempted,normal_rx_open;
    int (*confirm_muted_locked)(void *,int);
};
static int fail,group,claims,rxsets,txsets,started,stops,offs,checks,vi,epoch;
static int check(void *p,int gen){checks++;return fail==1 ? -EIO:0;}
static int flame_vi_epoch_check(void *m,bool cal){epoch++;return (fail==8&&epoch==2)?-ESTALE:0;}
static int q6afe_flame_dai_muted_rx_group(void*d,void*m,bool claim,int*k){
 if(claim){
    assert(!group&&!*k&&checks);claims++;
    if(fail==2)return -EIO;
    *k=7;if(fail==9)return -ETIMEDOUT;
    group=1;return 0;
 }
 assert(*k==7&&!started);
 if(!group||fail==10)return -EUCLEAN;
 *k=0;group=0;offs++;return 0;
}
static int flame_audio_owner_apply_port_locked(void *o,int side){
 if(!side){rxsets++;return (!group||fail==3)?-EINVAL:0;}
 assert(group&&rxsets==1);txsets++;return fail==4?-EPROTO:0;
}
static int flame_audio_owner_muted_rx_ready_locked(void*o){return vi?0:-EAGAIN;}
static int q6afe_flame_dai_muted_rx_start(void *d,void*m,int k){
 assert(vi&&group&&k==7&&rxsets==1&&txsets==1&&checks>=2);started=1;return 0;
}
static int q6afe_flame_dai_muted_rx_stop(void*d,void*m,int k){
 assert(k==7&&started);stops++;started=0;return 0;
}
static int q6afe_tdm_dai_is_started_ack(void*d){return started&&fail!=6;}
static int flame_audio_owner_apply_cirrus_locked(void *o){return fail==7?-EIO:0;}
static int flame_cirrus_guard_playback_check(void*g,int n){return 0;}
static int flame_vi_feedback_config_locked(void*m){return 0;}
"""
main=r"""
int main(void){
 for(int j=0;j<100;j++) for(fail=0;fail<=11;fail++){
    group=claims=rxsets=txsets=started=stops=offs=checks=vi=epoch=0;
    g.calibration_valid=fail!=11;
    struct qcom_flame_vi_machine m={.rx=&rx,.guard=&g,.tx_open=true,.confirm_muted_locked=check};
    int r=qcom_flame_vi_afe_prepare_locked(&m);
#ifdef BASE
    assert(!fail&&r==-EINVAL&&rxsets==1&&!group&&!claims);
    puts("Baseline: modeled ungrouped RX SET rejected");return 0;
#endif
    assert(!started);
    switch(fail){
     case 1:case 11: assert(r&&!claims&&!rxsets);break;
     case 2:case 9:assert(r&&!rxsets);break;
     case 8:assert(r==-ESTALE&&group&&!rxsets);break;
     case 3:assert(r==-EINVAL&&!txsets);break;
     case 4:assert(r==-EPROTO&&txsets);break;
     default:
       assert(!r&&claims==1&&group&&txsets);
       assert(qcom_flame_vi_afe_prepare_locked(&m)==-EBUSY);
       vi=fail!=5;
       r=flame_vi_muted_rx_begin_locked(&m);
       assert(!!r==(fail>=5&&fail<=7));
       assert(started==vi&&claims==1);
       if(started)assert(flame_vi_muted_rx_begin_locked(&m)==-EBUSY);
    }
    int had=started, claimed=group;
    r=flame_vi_muted_rx_retire_locked(&m);
    assert(stops==had);
    if(fail==9||fail==10)assert(r&&m.muted_rx_cookie&&!offs);
    else {
       assert(!r&&!group&&!m.muted_rx_cookie&&offs==claimed);
       assert(!flame_vi_muted_rx_retire_locked(&m)&&offs==claimed&&stops==had);
       assert(flame_vi_muted_rx_begin_locked(&m)==-ESTALE);
    }
 }
 puts("PASS 12 scenarios x 100, including unknown group, prepare failure, cancellation and STOP/OFF");
}
"""
with tempfile.TemporaryDirectory() as d:
    exe=d+'/test'
    subprocess.run(['cc','-std=c11','-Wall','-Werror','-fsanitize=undefined','-fno-sanitize-recover=all',
      '-x','c','-','-o',exe],input=('#define BASE\n' if base else '')+driver+body+main,text=True,check=True)
    subprocess.run([exe],check=True)
