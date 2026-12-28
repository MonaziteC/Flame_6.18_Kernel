#!/usr/bin/env python3
"""Execute exact R12 read-only mixer entry and transaction bodies with host doubles.
No phone, APR transport, or DMA allocation.
"""
from pathlib import Path
import subprocess, sys, tempfile
if len(sys.argv)!=2: raise SystemExit("usage: test_media.py <integrated R12 ACK tree>")
p=Path(sys.argv[1])/'sound/soc/qcom/qdsp6'
core=(p/'q6core.c').read_text()
media=(p/'flame-media.c').read_text()
assert core.count('apr_send_pkt(')==1 and 'fl_avcs_xfer(' not in core
media_pre=r'''
#include <stdint.h>
#include <stdbool.h>
#include <stdlib.h>
#include <stdio.h>
#include <string.h>
#include <assert.h>
#include <errno.h>
#include <limits.h>
#define BIT(n) (1UL<<(n))
#define FM_VERSION 12
#define FM_GLOBAL_SIZE 39588
#define GFP_KERNEL 0
struct device{struct device *parent;};
struct snd_soc_card{struct device *dev;};
struct apr_device{struct device dev;};
struct firmware{const void *data;size_t size;};
struct fm_profile{int bits;};
struct mutex{int held;};
struct flame_audio_provider_view{struct apr_device* afe;void *core;};
struct snd_kcontrol{void* owner;};
struct snd_ctl_elem_value{struct{struct{long value[1];}integer;}value;};
#define snd_kcontrol_chip(k) ((k)->owner)
static bool mutex_trylock(struct mutex *l){if(l->held)return false;l->held=1;return true;}
static void mutex_lock(struct mutex*l){assert(mutex_trylock(l));}
static void mutex_unlock(struct mutex*l){assert(l->held);l->held=0;}
static struct mutex pair_lock;
static struct mutex* flame_audio_provider_pair_lock(void*p){return &pair_lock;}
static void snd_soc_dpcm_mutex_lock(void*c){}
static void snd_soc_dpcm_mutex_unlock(void*c){}
#define dev_info(d,...) ((void)(d), printf(__VA_ARGS__))
#define kzalloc(n,flags) calloc(1,n)
#define vfree(p) free(p)
#define kfree_sensitive(p) free(p)
'''
media_enums=media[media.index('enum fm_field {'):media.index('struct flame_media {')]
media_stubs=r'''
struct flame_media{
 struct snd_soc_card* card;
 void *pair;
 struct device *stream,*routing;
 void *top,*bottom;
 struct mutex lock;
 int report[F_N],attempts,binding_error;
 bool frozen;
};
static struct device bus,streamparent={.parent=&bus},stream={.parent=&streamparent},routing={.parent=&streamparent},carddev;
static struct apr_device afe={.dev={.parent=&bus}};
static struct snd_soc_card card={.dev=&carddev};
static int phase,ready_calls,owner_calls,closes,files,preflights;
static int fm_files_check(struct fm_profile *p,int mode,void**global,int*step){
 assert(mode==1);files++;p->bits=16;*global=calloc(1,FM_GLOBAL_SIZE);*step=7;
 return phase==7?-EINVAL:0;
}
static int flame_audio_provider_pair_view_locked(void*pair,struct flame_audio_provider_view*v){
 v->afe=&afe;v->core=&afe;return phase==8?-ENODEV:0;
}
static bool q6afe_instance_id_pcm_active(struct snd_soc_card*c){return phase==9;}
static int cs35l36_flame_output_preflight(void*c,void*a,void*b){preflights++;return phase==11?-EIO:0;}
static int cs35l36_flame_output_close(void*c,void*a,void*b){closes++;return phase==12 || (phase==28 && closes==2)?-EIO:0;}
static int q6core_flame_require_adsp_ready(void*c){assert(c==&afe);ready_calls++;return phase==39?-EAGAIN:0;}
static int q6core_flame_register_mapped(void*c,struct device*d,const struct firmware*f,int*step){
 assert(ready_calls==1 && closes==1 && preflights==1 && c==&afe && d==&stream && f->size==FM_GLOBAL_SIZE);
 owner_calls++;
 if(phase==33||phase==34){*step=phase;return -EIO;}
 *step=40;return phase==41?0:-EOPNOTSUPP;
}
'''
media_bodies=media[media.index('static int fm_transaction('):media.index('static int fm_info(')]+media[media.index('static int fm_put('):media.index('static const struct snd_kcontrol_new fm_controls[]')]
media_main=r'''
static void one(int fail){
 struct flame_media m={.card=&card,.stream=&stream,.routing=&routing};
 struct snd_kcontrol k={.owner=&m};
 struct snd_ctl_elem_value value={.value.integer.value={1}};
 int ret;
 phase=fail;files=preflights=closes=ready_calls=owner_calls=0;
 ret=fm_put(&k,&value);
 assert(m.frozen && m.attempts==1 && files==1 && !m.lock.held && !pair_lock.held);
 assert(m.report[F_VERSION]==12 && m.report[F_COUNT]==1 && m.report[F_MODE]==1 && m.report[F_FROZEN]==1);
 assert(m.report[F_ASM_CLOSE]==0 && m.report[F_ADM_CLOSE]==0 && !m.report[F_SESSION]);
 if(!fail){
  int expected[F_N]={12,1,1,40,95,16,0,0,0,2,0,0,1};
  assert(ret==-EOPNOTSUPP && !memcmp(m.report,expected,sizeof expected) && ready_calls==1 && owner_calls==1 && closes==2);
 }else{
  assert(ret<0 && m.report[F_ERROR]>0 && m.report[F_STEP]==((fail==28||fail==41)?40:fail));
  assert(!m.report[F_FLAGS]);
  if(fail==41)assert(ret==-EPROTO);
  if(fail==7||fail==8||fail==9||fail==11||fail==12)assert(!ready_calls && !owner_calls);
  if(fail==39)assert(ready_calls==1 && !owner_calls);
  if(fail==28)assert(ready_calls==1 && owner_calls==1 && m.report[F_GATE]>1000);
 }
 int old=owner_calls;
 assert(fm_put(&k,&value)==-EIO && owner_calls==old && m.attempts==1);
 value.value.integer.value[0]=2;
 assert(fm_put(&k,&value)==-EINVAL && owner_calls==old && m.attempts==1);
}
int main(void){
 int fail[]={0,7,8,9,11,12,28,33,34,39,41};
 for(int i=0;i<sizeof(fail)/sizeof(fail[0]);i++)one(fail[i]);
 puts("PASS read-only mixer entry: 11 cases + repeated-attempt/old-mode rejection");
}
'''

with tempfile.TemporaryDirectory(prefix='flame-media-r12-') as td:
 f=Path(td)/'media.c';f.write_text(media_pre+media_enums+media_stubs+media_bodies+media_main)
 o=Path(td)/'media'
 subprocess.run(['cc','-Wall','-Werror','-fsanitize=undefined','-fno-sanitize-recover=all',str(f),'-o',str(o)],check=True)
 subprocess.run([str(o)],check=True)
assert '"Flame AVCS R12 Command"' in media and '"Flame AVCS R12 Result"' in media
for bad in ['"Flame Media Command"','q6asm_open_write(', 'q6adm_open(', 'q6core_flame_global_ack_ticket(', 'q6afe_flame_static_prepare(', 'q6afe_instance_id_mark_attempted(']:
 assert bad not in media,bad
print('PASS no obsolete mixer names or AFE/ASM/ADM/REGISTER ticket path')
