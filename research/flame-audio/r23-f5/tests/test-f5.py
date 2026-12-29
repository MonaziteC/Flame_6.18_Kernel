#!/usr/bin/env python3
"""Compile the exact production F5 boot-control and mixer-scan C helpers.
No actual audio hardware, DSP, writable sysfs, or Android service invoked.
"""
from pathlib import Path
import tempfile, subprocess, difflib
import argparse
p=argparse.ArgumentParser();p.add_argument('f4_caf',type=Path);p.add_argument('f5_caf',type=Path);args=p.parse_args()
root=args.f5_caf.resolve()/'hal';expected=Path(__file__).resolve().parent.parent/'source/r23-f5-hal-boot-recovery.patch'
hal=(root/'audio_hw.c').read_text(); util=(root/'audio_extn/utils.c').read_text(); plat=(root/'msm8974/platform.c').read_text()
boot=hal[hal.index('static bool flame_first_adev_attempted;'):hal.index('//cache last MBDRC cal step level')]
scan=util[util.index('static bool flame_control_absent'):util.index('void audio_extn_utils_close_snd_mixer(')]
# Important ordering is tested from the actual integration source as well,
# not substituted with an idealized standalone state machine.
openfn=hal[hal.index('static int adev_open(const hw_module_t *module'):hal.index('static struct hw_module_methods_t hal_module_methods')]
assert openfn.index('if (flame_cold_missing_terminal)')<openfn.index('adev = calloc')<openfn.index('adev->platform = platform_init')<openfn.index('flame_cold_missing_terminal=true')<openfn.index('platform_flame_begin_normal')
assert openfn.index('adev_open_err:')<openfn.index('free(adev);',openfn.index('adev_open_err:'))<openfn.index('flame_boot_publish_pid(FLAME_COLD_MISSING_PID_PROP)')<openfn.rindex('pthread_mutex_unlock(&adev_init_lock)')
assert 'first_adev_attempt && !audio_device_ref_count && !adev->mixer' in openfn
outfn=hal[hal.index('int adev_open_output_stream('):hal.index('void adev_close_output_stream(')]
assert outfn.index('io_streams_map_insert(adev, &out->stream.common')<outfn.index('list_add_tail(&adev->active_outputs_list')<outfn.index('if (flame_primary_open) flame_boot_primary_nominate(out)')<outfn.index('error_open:')
assert 'flame_boot_primary_report(' not in outfn
patchfn=hal[hal.index('int adev_create_audio_patch('):hal.index('int adev_release_audio_patch(')]
assert patchfn.index('route_output_stream((struct stream_out *) stream')<patchfn.index('hashmapPut(adev->patch_map')<patchfn.index('speaker_patch_committed=native_txn && new_patch')<patchfn.index('flame_boot_primary_report(out)')<patchfn.index('pthread_mutex_unlock(&flame_patch_lifetime)')
assert 'hashmapGet(adev->patch_map,(void *)(intptr_t)*handle)==p_info' in patchfn
assert 'sinks[0].ext.device.type==AUDIO_DEVICE_OUT_SPEAKER' in patchfn and 'out->standby && !out->flame_route_error' in patchfn
assert 'devices==AUDIO_DEVICE_OUT_SPEAKER &&' in outfn and 'flags==(AUDIO_OUTPUT_FLAG_PRIMARY|AUDIO_OUTPUT_FLAG_FAST)' in outfn and 'platform_get_pcm_device_id(out->usecase,PCM_PLAYBACK)==13' in outfn
assert hal.index('flame_boot_primary_retire(out);',hal.index('void adev_close_output_stream('))<hal.index('io_streams_map_remove(adev, out->handle);',hal.index('void adev_close_output_stream('))
assert hal.index('flame_boot_primary_retire_device(adev_temp)')<hal.index('platform_flame_stop_normal(adev_temp->platform)')
assert 'ret=flame_boot_claim_live_primary(pd->adev,ctl)' in plat and 'flame_native_boot_blocked() ||' in plat
C=r'''
#define _GNU_SOURCE
#include <stdio.h>
#include <stdlib.h>
#include <stdbool.h>
#include <string.h>
#include <errno.h>
#include <limits.h>
#include <unistd.h>
#include <sys/stat.h>
#include <pthread.h>
#include <assert.h>
#define PROPERTY_VALUE_MAX 128
#define ALOGE(...) ((void)0)
#define ALOGI(...) ((void)0)
#define ALOGD(...) ((void)0)
struct audio_device {int dummy;};
struct stream_out {struct audio_device *dev;};
struct mixer_ctl {int dummy;};
struct mixer {int dummy;};
static char board[128],stage[128],oldpid[128],primary[128];
static int pid=200,fail_publish,fail_clear,claim_count,clear_count,ret_claim;
static char *find_prop(const char *key){if(!strcmp(key,"ro.product.vendor.device"))return board;if(!strcmp(key,"vendor.flame.audio.persist_stage"))return stage;if(!strcmp(key,"ro.vendor.flame.audio.cold_missing_pid"))return oldpid;if(!strcmp(key,"vendor.flame.audio.primary_open_pid"))return primary;abort();}
static int property_get(const char *key,char *buf,const char *d) {char*s=find_prop(key);strcpy(buf,*s?s:d);return strlen(buf);}
static int property_set(const char *key,const char *val){char*s=find_prop(key);if(s==primary&&strcmp(val,"0")&&fail_publish){if(fail_publish==2)strcpy(s,val);return -1;}if(s==primary&&!strcmp(val,"0")){clear_count++;if(fail_clear)return -1;}if(s==oldpid&&*s)return -1;strcpy(s,val);return 0;}
static int my_getpid(void){return pid;}
#define getpid my_getpid
static int mixer_ctl_set_value(struct mixer_ctl*c,int n,int v){assert(c&&n==0&&v==1);claim_count++;return ret_claim;}
#define MAX_SND_CARD 8
#define RETRY_US 1000000
#define RETRY_NUMBER 40
__attribute__((visibility("hidden"))) int audio_extn_utils_open_snd_mixer_reason(struct mixer **,bool *);
static int observed_nodes,open_calls,sleep_calls,close_calls,scenario;
static struct mixer card;
static int mocked_lstat(const char *p,struct stat *s){(void)s;assert(!strncmp(p,"/dev/snd/controlC",17));observed_nodes++;if(scenario==1|| (scenario==4&&observed_nodes==2))return 0;errno=scenario==2?EACCES:ENOENT;return -1;}
#define lstat mocked_lstat
static int mocked_usleep(unsigned us){assert(us==1000000);sleep_calls++;return 0;}
#define usleep mocked_usleep
static struct mixer *mixer_open(int n){assert(n>=0&&n<8);open_calls++;return ((scenario==3||scenario==5||scenario==6)&&n==0&&open_calls==1)?&card:NULL;}
static char *mixer_get_name(struct mixer *m){assert(m==&card);return "actual-card";}
static void *hw_info_init(const char *s){assert(!strcmp(s,"actual-card"));return scenario==3?NULL:(void*)1;}
static void hw_info_deinit(void *x){assert(x==(void*)1);}
static void mixer_close(struct mixer *m){assert(m==&card);close_calls++;}
static char *mocked_strdup(const char *s){if(scenario==6)return NULL;return strdup(s);}
#define strdup mocked_strdup
'''+boot+scan+r'''
static void reset_props(void){strcpy(board,"flame");stage[0]=primary[0]=oldpid[0]=0;pid=200;fail_publish=fail_clear=claim_count=clear_count=ret_claim=0;flame_primary_open_attempted=false;flame_boot_primary_candidate=NULL;flame_boot_primary_owner=NULL;}
static void reset_scan(int n){scenario=n;observed_nodes=open_calls=sleep_calls=close_calls=0;}
int main(void){
    struct mixer *m=NULL;bool missing=false;
    reset_scan(0);assert(audio_extn_utils_open_snd_mixer_reason(&m,&missing)==-1&&missing&&!m&&open_calls==320&&observed_nodes==640&&sleep_calls==40);
    for(int i=1;i<=4;i++){reset_scan(i);missing=true;assert(audio_extn_utils_open_snd_mixer_reason(&m,&missing)==-1&&!missing&&!m&&sleep_calls==40);}
    reset_scan(5);missing=true;assert(audio_extn_utils_open_snd_mixer_reason(&m,&missing)==0&&!missing&&m==&card);
    reset_scan(6);missing=true;assert(audio_extn_utils_open_snd_mixer_reason(&m,&missing)==-1&&!missing&&!m&&close_calls==1);
    reset_scan(0);missing=true;assert(audio_extn_utils_open_snd_mixer_reason(NULL,&missing)==-1&&!missing&&observed_nodes==0);
    reset_scan(0);assert(audio_extn_utils_open_snd_mixer(&m)==-1&&!m&&observed_nodes==0&&open_calls==320);
    puts("9 production scan scenarios PASS (absence-only, EACCES, visible node, raced node, wrong card, valid mixer, allocation, invalid argument, original ABI)");
    reset_props(); assert(flame_board()&&flame_cold_miss_pre_ready()&&flame_boot_adev_admission()==0);
    const char *stages[]={"","mount","bind","verify","verified_hold","recovery_stop","recovery_start","blocked","ready","bogus"};
    for(int i=0;i<10;i++){strcpy(stage,stages[i]);assert(flame_cold_miss_pre_ready()==(i<=4));assert(flame_boot_adev_admission()==(i==7?-EAGAIN:0));}
    strcpy(oldpid,"200");
    for(int i=0;i<10;i++){strcpy(stage,stages[i]);assert(!flame_cold_miss_pre_ready()&&flame_boot_adev_admission()==-ENODEV);}
    pid=201;
    for(int i=0;i<10;i++){strcpy(stage,stages[i]);assert(flame_boot_adev_admission()==((i==6||i==8)?0:-EAGAIN));}
    const char *bad[]={"-1"," 200","+200","0","0200","200!","999999999999999999999999999"};for(int i=0;i<7;i++){strcpy(oldpid,bad[i]);assert(flame_boot_adev_admission()==-EPROTO);}
    puts("47 actual boot/PID phase tests PASS (stale old PID denied, unexpected replacement held, ready/new launch only, malformed PID fail closed)");
    struct audio_device d1,d2;struct stream_out o1={&d1},o2={&d1},o3={&d2};struct mixer_ctl ctl;
    reset_props();strcpy(stage,"verified_hold");flame_boot_primary_nominate(&o1);flame_boot_primary_report(&o1);assert(!strcmp(primary,"200")&&flame_boot_primary_live(&d1));
    assert(!flame_boot_primary_live(&d2)&&flame_boot_claim_live_primary(&d1,&ctl)==-ESTALE&&claim_count==0);
    flame_boot_primary_retire(&o2);assert(flame_boot_primary_live(&d1)&&!strcmp(primary,"200"));
    strcpy(stage,"ready");assert(flame_boot_claim_live_primary(&d2,&ctl)==-ESTALE&&claim_count==0);
    ret_claim=-EPERM;assert(flame_boot_claim_live_primary(&d1,&ctl)==-EPERM&&claim_count==1);
    flame_boot_primary_retire(&o1);assert(!flame_boot_primary_live(&d1)&&!strcmp(primary,"0"));
    assert(flame_boot_claim_live_primary(&d1,&ctl)==-ESTALE&&claim_count==1);
    flame_boot_primary_nominate(&o2);flame_boot_primary_report(&o2);assert(!flame_boot_primary_live(&d1)&&!strcmp(primary,"0"));
    reset_props();fail_publish=1;flame_boot_primary_nominate(&o1);flame_boot_primary_report(&o1);strcpy(stage,"ready");assert(!flame_boot_primary_live(&d1)&&flame_boot_claim_live_primary(&d1,&ctl)==-ESTALE&&!claim_count);
    reset_props();fail_publish=2;fail_clear=1;flame_boot_primary_nominate(&o1);flame_boot_primary_report(&o1);strcpy(stage,"ready");assert(!strcmp(primary,"200")&&!flame_boot_primary_live(&d1)&&flame_boot_claim_live_primary(&d1,&ctl)==-ESTALE&&!claim_count);
    reset_props();flame_boot_primary_nominate(&o1);flame_boot_primary_report(&o1);fail_clear=1;flame_boot_primary_retire(&o1);strcpy(stage,"ready");assert(!strcmp(primary,"200")&&!flame_boot_primary_live(&d1)&&flame_boot_claim_live_primary(&d1,&ctl)==-ESTALE&&!claim_count);
    reset_props();flame_boot_primary_nominate(&o1);flame_boot_primary_report(&o1);strcpy(primary,"201");flame_boot_primary_retire(&o1);assert(!strcmp(primary,"201")&&!clear_count&&!flame_boot_primary_live(&d1));
    reset_props();flame_boot_primary_nominate(&o1);flame_boot_primary_report(&o1);flame_boot_primary_retire_device(&d2);assert(flame_boot_primary_live(&d1));flame_boot_primary_retire_device(&d1);assert(!flame_boot_primary_live(&d1)&&!strcmp(primary,"0"));
    reset_props();strcpy(stage,"blocked");flame_boot_primary_nominate(&o3);flame_boot_primary_report(&o3);assert(!flame_boot_primary_live(&d2)&&!primary[0]);
    reset_props();strcpy(stage,"recovery_start");flame_boot_primary_nominate(&o3);flame_boot_primary_report(&o3);assert(flame_boot_primary_live(&d2));
    puts("12 retained-stream / property failure / local claim gate scenario groups PASS");
    /* An AF-rejected candidate, or a close racing the real patch, never
     * reaches the external successful-primary PID or the local claim gate. */
    reset_props();flame_boot_primary_nominate(&o1);assert(!primary[0]&&!flame_boot_primary_live(&d1));
    flame_boot_primary_report(&o2);assert(!primary[0]&&!flame_boot_primary_live(&d1));
    flame_boot_primary_retire(&o1);flame_boot_primary_report(&o1);assert(!primary[0]&&!flame_boot_primary_live(&d1));
    flame_boot_primary_nominate(&o2);flame_boot_primary_report(&o2);assert(!strcmp(primary,"200")&&flame_boot_primary_live(&d1));
    reset_props();flame_boot_primary_nominate(&o1);flame_boot_primary_retire_device(&d1);flame_boot_primary_report(&o1);assert(!primary[0]&&!flame_boot_primary_live(&d1));
    reset_props();flame_boot_primary_nominate(&o1);flame_boot_primary_retire(&o2);flame_boot_primary_report(&o1);assert(!strcmp(primary,"200")&&flame_boot_primary_live(&d1));
    puts("6 candidate/committed-patch/close-race scenarios PASS");
    return 0;
}
'''
with tempfile.TemporaryDirectory() as d:
 p=Path(d)/'test.c';p.write_text(C);exe=p.with_suffix('');subprocess.run(['cc','-std=gnu11','-O2','-pthread',str(p),'-o',str(exe)],check=True);subprocess.run([str(exe)],check=True)
print('Production integration ordering PASS (first adev, 40-scan marker, published worker, actual stream, close and final adev close)')
old=args.f4_caf.resolve()
files=['hal/audio_hw.c','hal/audio_hw.h','hal/audio_extn/utils.c','hal/audio_extn/audio_extn.h','hal/msm8974/platform.c']
new=root.parent
patch=''.join('diff --git a/'+f+' b/'+f+'\n'+''.join(difflib.unified_diff((old/f).read_text().splitlines(True),(new/f).read_text().splitlines(True),fromfile='a/'+f,tofile='b/'+f)) for f in files)
assert patch==expected.read_text(), 'reproduced patch differs from frozen F5 patch'
print('Five-file F4-relative patch matched exactly (not modified).')
