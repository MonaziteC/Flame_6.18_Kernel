#!/usr/bin/env python3
"""Execute actual native conversion, real policy selection and CORE getter code
against host-only fixture I/O. No hardware, calibration file or DSP operation."""
from pathlib import Path
import subprocess, tempfile, argparse
ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('source_tree',type=Path);args=ap.parse_args();p=args.source_tree.resolve();u=(p/'hal/audio_extn/utils.c').read_text(); h=(p/'hal/flame_native_profile.c').read_text()
selector=u[u.index('static bool set_app_type_cfg('):u.index('void audio_extn_utils_update_stream_input_app_type_cfg(')]
selector+=u[u.index('int flame_native_output_profile('):u.index('void audio_extn_utils_update_stream_app_type_cfg_for_usecase(')]
ready=h[h.index('int flame_native_core_v3_ready('):]
pre=r'''
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>
#include <stdbool.h>
#include <stddef.h>
#include <assert.h>
#include <errno.h>
#include "flame_native_contract.h"
#define ALOGV(...) ((void)0)
#define ALOGI(...) ((void)0)
#define CODEC_BACKEND_DEFAULT_SAMPLE_RATE 48000
#define node_to_item(n,t,m) ((t *)((char *)(n)-offsetof(t,m)))
struct listnode { struct listnode *next,*prev; };
#define list_for_each(n,h) for((n)=(h)->next;(n)!=(h);(n)=(n)->next)
static void list_init(struct listnode*n){n->next=n->prev=n;}
static void list_add_tail(struct listnode*h,struct listnode*n){n->prev=h->prev;n->next=h;h->prev->next=n;h->prev=n;}
typedef int audio_format_t; typedef int audio_output_flags_t;
enum { AUDIO_FORMAT_PCM_16_BIT=1,AUDIO_FORMAT_PCM_24_BIT_PACKED=6,AUDIO_FORMAT_PCM_8_24_BIT=4,
AUDIO_OUTPUT_FLAG_PRIMARY=2,AUDIO_OUTPUT_FLAG_FAST=4,AUDIO_OUTPUT_FLAG_DEEP_BUFFER=8,
AUDIO_CHANNEL_OUT_STEREO=3,USECASE_AUDIO_PLAYBACK_LOW_LATENCY=1,USECASE_AUDIO_PLAYBACK_DEEP_BUFFER=2,
MIXER_CTL_TYPE_BOOL=1 };
struct mixer {const char *name;int exist,kind,count,value;}; struct mixer_ctl {struct mixer *m;};
const char *mixer_get_name(struct mixer*m){return m->name;}
static struct mixer_ctl c;
struct mixer_ctl *mixer_get_ctl_by_name(struct mixer*m,const char*name){assert(!strcmp(name,"Flame Native CORE V3 Ready"));c.m=m;return m->exist?&c:NULL;}
int mixer_ctl_get_type(struct mixer_ctl*c_){return c_->m->kind;}
int mixer_ctl_get_num_values(struct mixer_ctl*c_){return c_->m->count;}
int mixer_ctl_get_value(struct mixer_ctl*c_,unsigned i){assert(i==0);return c_->m->value;}
struct stream_app_type_cfg{int app_type;uint32_t sample_rate,bit_width;};
struct stream_format{struct listnode list; int format;};
struct stream_sample_rate{struct listnode list;uint32_t sample_rate;};
struct streams_io_cfg{struct listnode list,format_list,sample_rate_list;union {int out_flags;} flags;char profile[8];struct stream_app_type_cfg app_type_cfg;};
struct stream_out{uint32_t sample_rate,channel_mask;char profile[8];int usecase,hal_ip_format;uint32_t bit_width;struct stream_app_type_cfg app_type_cfg;};
struct audio_device{struct mixer*mixer;struct listnode streams_output_cfg_list;};
'''
post=r'''
static void mk(struct streams_io_cfg *cfg,struct stream_format *f,struct stream_sample_rate *r,int deep){
  memset(cfg,0,sizeof(*cfg));list_init(&cfg->format_list);list_init(&cfg->sample_rate_list);
  cfg->flags.out_flags=deep?AUDIO_OUTPUT_FLAG_DEEP_BUFFER:AUDIO_OUTPUT_FLAG_PRIMARY;
  cfg->app_type_cfg.app_type=deep?69940:69936;cfg->app_type_cfg.bit_width=deep?24:16;
  f->format=deep?AUDIO_FORMAT_PCM_24_BIT_PACKED:AUDIO_FORMAT_PCM_16_BIT;r->sample_rate=48000;
  list_add_tail(&cfg->format_list,&f->list);list_add_tail(&cfg->sample_rate_list,&r->list);
}
int main(void){
 unsigned count=0; unsigned seed=19;
 for(unsigned i=0;i<131072;i++) {
   uint8_t in[6],out[12]; memset(out,0x5a,sizeof(out));
   seed=1664525U*seed+1013904223U; uint32_t l=seed&0xffffff; seed=1664525U*seed+1013904223U; uint32_t r=seed&0xffffff;
   if(i<4){uint32_t edge[]={0,0x7fffff,0x800000,0xffffff};l=edge[i];r=edge[3-i];}
   for(unsigned j=0;j<3;j++){in[j]=l>>(8*j);in[3+j]=r>>(8*j);}
   assert(flame_native_expand_s24(in,6,out,8)==0);
   uint32_t a=0,b=0;for(unsigned j=0;j<4;j++){a|=(uint32_t)out[j]<<(8*j);b|=(uint32_t)out[j+4]<<(8*j);}
   assert(a==(l|((l&0x800000)?0xff000000:0)));assert(b==(r|((r&0x800000)?0xff000000:0)));
   for(unsigned j=8;j<12;j++)assert(out[j]==0x5a);
   count++;
 }
 uint8_t in[24]={0},out[32];
 for(size_t n=0;n<=24;n++) for(size_t cap=0;cap<=32;cap++) {
   memset(out,0xa5,32);bool ok=n%6==0 && n/3<=cap/4;
   assert((flame_native_expand_s24(in,n,out,cap)==0)==ok);
   if(!ok)for(unsigned j=0;j<32;j++)assert(out[j]==0xa5);count++;
 }
 assert(flame_native_expand_s24(NULL,6,out,8)<0);assert(flame_native_expand_s24(in,6,NULL,8)<0);assert(flame_native_expand_s24(in,6,in,8)<0);count+=3;
 assert(flame_native_expand_s24(in,SIZE_MAX-3,out,8)<0);count++;
 struct mixer m={.name="Google-Pixel-4",.exist=1,.kind=MIXER_CTL_TYPE_BOOL,.count=1,.value=1};
 struct audio_device d={.mixer=&m};
 for(int mode=0;mode<2;mode++)for(int bad=0;bad<13;bad++) {
   struct streams_io_cfg cfg; struct stream_format f; struct stream_sample_rate r;mk(&cfg,&f,&r,mode);
   struct stream_out o={.sample_rate=48000,.channel_mask=3,.usecase=mode?2:1,.hal_ip_format=mode?6:1,.bit_width=mode?24:16}; list_init(&d.streams_output_cfg_list);
   if(bad!=1)list_add_tail(&d.streams_output_cfg_list,&cfg.list);
   switch(bad) {case 2:o.sample_rate=44100;break;case 3:o.channel_mask=1;break;case 4:o.hal_ip_format=4;break;case 5:o.bit_width=32;break;case 6:cfg.app_type_cfg.app_type=1;break;case 7:cfg.flags.out_flags=32;break;case 8:r.sample_rate=96000;break;case 9:cfg.app_type_cfg.bit_width=1;break;case 10:strcpy(o.profile,"bad");break;case 11:m.name="sm8150-iaxxx-flame-snd-card";break;case 12:o.usecase=77;break;}
   const int ret=flame_native_output_profile(&d,&o);
   if(!bad){assert(!ret&&o.app_type_cfg.app_type==(mode?69940:69936)&&o.app_type_cfg.sample_rate==48000&&o.app_type_cfg.bit_width==(mode?24:16));}else assert(ret<0);
   m.name="Google-Pixel-4";count++;
 }
 for(int exist=0;exist<2;exist++) for(int k=0;k<3;k++) for(int n=0;n<3;n++)for(int val=-4;val<4;val++) {m.exist=exist;m.kind=k;m.count=n;m.value=val;assert((flame_native_core_v3_ready(&m)==0)==(exist&&k==MIXER_CTL_TYPE_BOOL&&n==1&&val==1));count++;}
 m.name="sm8150-iaxxx-flame-snd-card";assert(flame_native_core_v3_ready(&m)<0);assert(flame_native_core_v3_ready(NULL)<0);count+=2;
 printf("PASS exact production repack, real OEM profile selector and HAL CORE readiness getter; %u cases\n",count);return 0;
}
'''
# Actual source order and guarded error result are also mandatory.
s=(p/'hal/acdb.c').read_text(); ix=s.index('if (!result) result=flame_native_core_v3_ready(mixer);');assert ix>s.index('native_acquired=!result && is_init();') and ix<s.index('result = check_and_set_instance_id_support(mixer, *id_support);',ix)
a=(p/'hal/audio_hw.c').read_text(); assert 'return ret<0?ret:-EIO;' in a and 'if (!native_output || !ret) update_frames_written' in a and 'done+=n;' in a
with tempfile.TemporaryDirectory(prefix='r17-native-tests-') as t:
 q=Path(t); f=q/'test.c';f.write_text(pre+selector+ready+post)
 subprocess.run(['cc','-std=c11','-Wall','-Wextra','-Werror','-Wno-misleading-indentation','-fsanitize=undefined','-fno-sanitize-recover=all','-I'+str(p/'hal'),str(f),'-o',str(q/'test')],check=True)
 subprocess.run([str(q/'test')],check=True)
