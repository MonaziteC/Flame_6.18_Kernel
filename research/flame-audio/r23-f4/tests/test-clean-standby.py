#!/usr/bin/env python3
"""Actual clean-standby getter authority and actual kernel retirement transport/readback
call order. Quiescent helper fault mocked; no hardware claims."""
import sys,tempfile,subprocess
from pathlib import Path
K=Path(sys.argv[1]);owner=(K/'sound/soc/qcom/qdsp6/flame-audio-owner.c').read_text();machine=(K/'sound/soc/qcom/flame-vi-machine.c').read_text();binder=(K/'sound/soc/qcom/flame-machine-binder.c').read_text()
def ex(s,m):
 i=s.index(m);j=s.index('{',i)+1;n=1
 while n:n+=(s[j]=='{')-(s[j]=='}');j+=1
 return s[i:j]
q=ex(owner,'static int flame_owner_standby_quiescent_locked(')
for x in ['s->guard.live','o->last_guard_epoch != generation','o->output_fault','o->amp_fault','s->media_runtime','s->media_retired','m->normal_rx_open','m->tx_open','m->close_error','m->muted_rx_cookie','q6afe_tdm_dai_is_quiescent','q6afe_flame_dai_group_idle','flame_afe_lease_check_epoch','qcom_flame_vi_machine_retired_locked']:
 assert x in q,x
r=ex(machine,'int qcom_flame_vi_machine_retired_locked(')
for x in ['m->normal_retire_complete','m->normal_retire_pending','m->normal_retire_generation != generation','m->guard_generation != generation','m->muted_rx_cookie','m->close_error','q6afe_tdm_dai_is_quiescent','q6afe_flame_dai_group_idle','q6afe_flame_dai_normal_rx_borrowed','m->confirm_muted_locked']:
 assert x in r
# exact binding physical getter uses owner lock, no power enable.
assert 'return cs35l36_flame_dapm_gate_observe_closed_locked(b->dapm_gate);' in binder
assert 'qcom_flame_vi_machine_retired_locked(m, generation, observe_only)' in q
assert 'observe_only ? m->observe_muted_locked' in r
pre=r'''
#include <assert.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdint.h>
#include <errno.h>
struct flame_audio_owner_session {bool clean_standby;uint64_t guard_generation;};
struct machine {bool close_error;};struct flame_audio_provider_view {int x;};
struct flame_audio_owner {int*lock;struct flame_audio_owner_session*session;struct machine*machine;bool output_fault,amp_fault;};
struct snd_kcontrol{void*chip;};struct snd_ctl_elem_value{struct{struct{long value[1];}integer;}value;};
static int credential,view_error,quiescent_error,calls;static bool same;
#define snd_kcontrol_chip(k) ((k)->chip)
#define current_cred() ((void*)0)
static int flame_audio_cal_normal_cred(void*ignored){(void)ignored;return credential;}
#define mutex_lock(l) do{assert(!*(l));*(l)=1;}while(0)
#define mutex_unlock(l) do{assert(*(l));*(l)=0;}while(0)
static bool flame_owner_same_hal_locked(struct flame_audio_owner*o,struct flame_audio_owner_session*s){assert(*o->lock);return same&&s;}
static int flame_owner_view_locked(struct flame_audio_owner*o,struct flame_audio_owner_session*s,struct flame_audio_provider_view*v){assert(*o->lock&&s);(void)v;return view_error;}
static int flame_owner_standby_quiescent_locked(struct flame_audio_owner*o,struct flame_audio_owner_session*s,uint64_t g,bool observe_only){assert(*o->lock&&s&&g==7&&observe_only);calls++;return quiescent_error;}
'''
body=r'''
#define TRY(err,v,expectcalls) do {u.value.integer.value[0]=99;assert(flame_native_clean_standby_get(&k,&u)==(err));assert(u.value.integer.value[0]==(v)&&!lock&&calls==(expectcalls));}while(0)
int main(void){
 int lock=0;struct machine m={0};struct flame_audio_owner_session s={.guard_generation=7};struct flame_audio_owner o={.lock=&lock,.session=&s,.machine=&m};struct snd_kcontrol k={.chip=&o};struct snd_ctl_elem_value u={0};
 same=true;k.chip=NULL;TRY(-ENODEV,0,0);k.chip=&o;
 credential=-EPERM;TRY(-EPERM,0,0);credential=0;
 same=false;TRY(-EACCES,0,0);same=true;
 view_error=-ESTALE;TRY(-ESTALE,0,0);view_error=0;
 o.output_fault=true;TRY(-EIO,0,0);o.output_fault=false;
 o.amp_fault=true;TRY(-EIO,0,0);o.amp_fault=false;
 m.close_error=true;TRY(-EIO,0,0);m.close_error=false;
 TRY(-EAGAIN,0,0);s.clean_standby=true;
 quiescent_error=-EBUSY;TRY(-EBUSY,0,1);
 quiescent_error=-EIO;TRY(-EIO,0,2);
 quiescent_error=0;TRY(0,1,3);
 puts("PASS actual clean-standby getter 11 authority/fault/marker/current quiescence cases; static real AFE lease+physical closed readback chain.");
}
'''
with tempfile.TemporaryDirectory() as t:
 p=Path(t)/'t.c';p.write_text(pre+ex(owner,'static int flame_native_clean_standby_get(')+'\n'+body);b=Path(t)/'t'
 subprocess.run(['cc','-std=c11','-Wall','-Werror','-fsanitize=undefined','-fno-sanitize-recover=all',str(p),'-o',str(b)],check=True)
 subprocess.run([str(b)],check=True)
