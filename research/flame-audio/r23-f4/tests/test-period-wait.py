#!/usr/bin/env python3
from pathlib import Path
import subprocess,sys,tempfile
src=Path(sys.argv[1]).read_text()
def ex(sig):
 i=src.index(sig);j=src.index('{',i)+1;n=1
 while n:
  n+=(src[j]=='{')-(src[j]=='}');j+=1
 return src[i:j]
head=r'''
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <errno.h>
#include <string.h>
#define CONFIG_SND_SOC_QDSP6_FLAME_AVCS_V3_FACTORY 1
typedef uint32_t u32;typedef uint64_t u64;typedef unsigned long snd_pcm_uframes_t;
#define U64_MAX UINT64_MAX
#define SNDRV_PCM_ACCESS_RW_INTERLEAVED 3
struct iov_iter {unsigned char *data;size_t left;int fail;};
struct task_struct {int id;};static struct task_struct ta={1},tb={2};static struct task_struct*current=&ta;
typedef long snd_pcm_sframes_t;
#define READ_ONCE(x) (x)
#define WRITE_ONCE(x,v) ((x)=(v))
#define ASM_CLIENT_EVENT_CMD_RUN_DONE 1
#define ASM_CLIENT_EVENT_DATA_WRITE_DONE 2
#define Q6ASM_STREAM_RUNNING 2
#define Q6ASM_STREAM_STOPPED 1
#define SNDRV_PCM_STATE_XRUN 4
#define SNDRV_PCM_STREAM_PLAYBACK 0
#define SNDRV_PCM_STREAM_CAPTURE 1
#define pr_info(...) ((void)0)
struct snd_pcm_mmap_control{unsigned long appl_ptr;};
struct snd_pcm_runtime{void*private_data;unsigned long period_size,buffer_size,frame_bytes,dma_bytes,boundary;unsigned channels,access;unsigned char*dma_area;struct snd_pcm_mmap_control*control;long queued;bool running;};
struct snd_pcm_substream{int stream,lock;struct snd_pcm_runtime*runtime;};
struct flame_audio_owner{bool gate;};
struct audio_client{u32 token;u32 opcode;bool live;};
struct snd_soc_component{int dummy;};
struct q6asm_dai_rtd{struct snd_pcm_substream*substream;struct flame_audio_owner*flame_owner; struct audio_client*audio_client; u32 flame_wait_opcode,flame_wait_token;bool flame_quarantined,flame_retiring,flame_transport_error,flame_ever_protected,flame_first_period,flame_copy_pending,flame_copy_ready;u64 flame_copy_seq;struct task_struct*flame_copy_task;snd_pcm_uframes_t flame_copy_end;int event_lock; int state,flame_fedai,session_id;unsigned pcm_count,pcm_irq_pos,pcm_size;};
static unsigned sends,periods,stops;static bool sendfail;static void (*during_copy)(void);
static bool flame_audio_owner_gate_allows_pcm(struct flame_audio_owner*o,struct snd_pcm_substream*s){assert(s->lock);return o->gate;}
static bool q6asm_flame_normal_event_current(struct audio_client*a,u32 op,u32 token){return a->live&&a->opcode==op&&a->token==token;}
static long snd_pcm_playback_hw_avail(struct snd_pcm_runtime*r){return r->queued;}
static bool snd_pcm_running(struct snd_pcm_substream*s){return s->runtime->running;}
static unsigned long frames_to_bytes(struct snd_pcm_runtime*r,unsigned long f){return f*r->frame_bytes;}
static int snd_pcm_stop(struct snd_pcm_substream*s,int state){assert(s->lock&&state==SNDRV_PCM_STATE_XRUN);stops++;s->runtime->running=false;((struct q6asm_dai_rtd*)s->runtime->private_data)->state=Q6ASM_STREAM_STOPPED;return 0;}

#define spin_lock_irqsave(l,f) do{assert(!*(l));*(l)=1;(f)=0;}while(0)
#define spin_unlock_irqrestore(l,f) do{(void)(f);assert(*(l));*(l)=0;}while(0)
static unsigned long bytes_to_frames(struct snd_pcm_runtime*r,unsigned long b){return b/r->frame_bytes;}
static size_t copy_from_iter(void*dst,size_t n,struct iov_iter*it){if(it->fail)return 0;assert(n<=it->left);memcpy(dst,it->data,n);if(during_copy)during_copy();return n;}
static size_t copy_to_iter(void*src,size_t n,struct iov_iter*it){if(it->fail)return 0;assert(n<=it->left);memcpy(it->data,src,n);return n;}
static void q6asm_pcm_write_period(struct q6asm_dai_rtd*d){assert(d->substream->lock);assert(d->substream->runtime->queued>=d->substream->runtime->period_size);sends++;if(sendfail)d->flame_transport_error=true;}
static void snd_pcm_period_elapsed_under_stream_lock(struct snd_pcm_substream*s){assert(s->lock);periods++;s->runtime->queued-=s->runtime->period_size;}
#define snd_pcm_stream_lock_irqsave(s,f) do{assert(!(s)->lock);(s)->lock=1;(f)=0;}while(0)
#define snd_pcm_stream_unlock_irqrestore(s,f) do{(void)(f);assert((s)->lock);(s)->lock=0;}while(0)
'''
fns='\n'.join(ex(m) for m in ('static void flame_pcm_clear_copy(', 'static void flame_pcm_try_period(', 'static void flame_pcm_allow_period(', 'static void flame_pcm_deliver(', 'static int q6asm_dai_copy(', 'static int q6asm_dai_ack('))
main=r'''
static int ack(struct snd_pcm_substream*s){s->lock=1;int ret=q6asm_dai_ack(NULL,s);s->lock=0;return ret;}
static unsigned char data[1920],source[1920];
static struct snd_pcm_substream *gs;
static void early_foreign_ack(void){struct task_struct*save=current;current=&tb;assert(ack(gs)==-EPROTO);current=save;}
static void stop_during_copy(void){flame_pcm_clear_copy(gs->runtime->private_data);}

static int copy_frames(struct snd_pcm_substream*s,unsigned n){
 struct snd_pcm_runtime*r=s->runtime;unsigned long begin=r->control->appl_ptr,pos=(begin%r->buffer_size)*r->frame_bytes;
 struct iov_iter it={.data=source,.left=sizeof(source)};
 int ret=q6asm_dai_copy(NULL,s,0,pos,&it,n*r->frame_bytes);
 if(ret)return ret;
 r->control->appl_ptr=(begin+n)%r->boundary;r->queued+=n;
 ret=ack(s);
 if(ret){r->control->appl_ptr=begin;r->queued-=n;}
 return ret;
}
int main(void){
 struct audio_client a={.token=7,.opcode=ASM_CLIENT_EVENT_CMD_RUN_DONE,.live=true};struct flame_audio_owner o={.gate=true};
 struct snd_pcm_mmap_control ctl={0};
 struct snd_pcm_runtime r={.period_size=240,.buffer_size=480,.frame_bytes=4,.queued=0,.running=true,.dma_bytes=1920,.boundary=1920,.channels=2,.access=SNDRV_PCM_ACCESS_RW_INTERLEAVED,.dma_area=data,.control=&ctl};
 struct snd_pcm_substream s={.runtime=&r};
 struct q6asm_dai_rtd d={.substream=&s,.flame_owner=&o,.audio_client=&a,.flame_ever_protected=true,.state=Q6ASM_STREAM_RUNNING,.pcm_size=1920,.pcm_count=960};
 r.private_data=&d;gs=&s;for(size_t i=0;i<sizeof(source);i++)source[i]=(unsigned char)i;
 flame_pcm_deliver(&d,a.opcode,a.token);assert(!sends&&!periods&&d.flame_wait_token==7);
 // Real first short prefix only. A pointer-only ack cannot synthesize the balance.
 assert(!copy_frames(&s,60));assert(!sends&&d.flame_wait_token==7);
 assert(ack(&s)==-EPROTO&&!sends);
 assert(!copy_frames(&s,179));assert(!sends&&d.flame_wait_token==7);
 assert(!copy_frames(&s,1));assert(sends==1&&!d.flame_wait_token);
 assert(ack(&s)==-EPROTO&&sends==1);
 // Real period completion and leftover prefix 40. Append true 200 across buffer wrap.
 assert(!copy_frames(&s,40));a.opcode=ASM_CLIENT_EVENT_DATA_WRITE_DONE;a.token=8;
 flame_pcm_deliver(&d,a.opcode,a.token);assert(periods==1&&r.queued==40&&sends==1&&d.flame_wait_token==8);
 assert(!copy_frames(&s,200));assert(sends==2&&!d.flame_wait_token&&ctl.appl_ptr==480);
 // Revoke gate while waiting; subsequent app copy still accepted but cannot send.
 assert(!copy_frames(&s,60));a.token=9;flame_pcm_deliver(&d,a.opcode,a.token);assert(periods==2&&d.flame_wait_token==9);
 o.gate=false;assert(!copy_frames(&s,180));assert(sends==2&&!d.flame_wait_token);o.gate=true;
 // Foreign-task pointer-only ack cannot consume valid pending copy; origin mismatch destroys it.
 struct iov_iter it={.data=source,.left=sizeof(source)};
 unsigned long old=ctl.appl_ptr,pos=(old%r.buffer_size)*r.frame_bytes;
 assert(!q6asm_dai_copy(NULL,&s,0,pos,&it,4));
 ctl.appl_ptr=old+1;current=&tb;assert(ack(&s)==-EPROTO&&d.flame_copy_ready);
 current=&ta;ctl.appl_ptr=old+2;assert(ack(&s)==-EPROTO&&!d.flame_copy_ready);
 ctl.appl_ptr=old+1;assert(ack(&s)==-EPROTO);ctl.appl_ptr=old;
 // Copy failure and STOP invalidation can't leave reusable ready marker.
 during_copy=early_foreign_ack;assert(!q6asm_dai_copy(NULL,&s,0,pos,&it,4));ctl.appl_ptr=old+1;assert(!ack(&s));ctl.appl_ptr=old;during_copy=NULL;
 during_copy=stop_during_copy;assert(q6asm_dai_copy(NULL,&s,0,pos,&it,4)==-ECANCELED&&!d.flame_copy_pending);during_copy=NULL;
 it.fail=1;assert(q6asm_dai_copy(NULL,&s,0,pos,&it,4)==-EFAULT&&!d.flame_copy_pending);
 it.fail=0;assert(!q6asm_dai_copy(NULL,&s,0,pos,&it,4));flame_pcm_clear_copy(&d);ctl.appl_ptr=old+1;assert(ack(&s)==-EPROTO);
 ctl.appl_ptr=old;
 // No stale token, even if a real copy was added. Rejected raw pointer can't authorize.
 d.flame_wait_opcode=a.opcode;d.flame_wait_token=7;assert(!copy_frames(&s,1));assert(sends==2&&!d.flame_wait_token);
 // Bad DMA geometry must stop/XRUN, *ack still accepts copied bytes* (no rollback/replay).
 d.flame_wait_token=a.token;d.pcm_count=100;assert(!copy_frames(&s,1));assert(stops==1&&d.flame_transport_error&&!d.flame_wait_token&&sends==2);
 d.state=Q6ASM_STREAM_RUNNING;r.running=true;d.pcm_count=960;d.flame_transport_error=false;d.flame_wait_token=a.token;
 sendfail=true;assert(!copy_frames(&s,1));assert(sends==3&&stops==2&&d.flame_transport_error&&!d.flame_wait_token);
 // Actual ALSA not running even when private state says RUNNING: old worker drops.
 r.running=false;d.state=Q6ASM_STREAM_RUNNING;a.token=10;flame_pcm_deliver(&d,a.opcode,a.token);assert(periods==2&&sends==3);
 // Non-target capture .ack no-op; generic read copy uses existing pointer formula.
 // Actual boundary wrap recognized; protected pointer-only mismatches are never accepted.
 d.flame_wait_token=0;d.state=Q6ASM_STREAM_STOPPED;r.running=false;ctl.appl_ptr=1919;
 assert(!q6asm_dai_copy(NULL,&s,0,1916,&it,4));ctl.appl_ptr=0;assert(!ack(&s)&&!d.flame_copy_pending);
 s.stream=SNDRV_PCM_STREAM_CAPTURE;d.flame_wait_token=a.token;assert(!ack(&s)&&sends==3&&stops==2);
 unsigned char output[8];memset(data+960,0xab,8);struct iov_iter ci={.data=output,.left=8};
 assert(!q6asm_dai_copy(NULL,&s,1,0,&ci,8));for(int i=0;i<8;i++)assert(output[i]==0xab);
 r.dma_area=NULL;assert(q6asm_dai_copy(NULL,&s,1,0,&ci,8)==-EINVAL);
 r.dma_area=data;r.channels=0;assert(q6asm_dai_copy(NULL,&s,1,0,&ci,8)==-EINVAL);
 puts("PASS actual period wait, true partial copy/complete publication, pointer-only and foreign/task invalidation, STOP, stale token, geometry/send failure no appl_ptr rollback, real ALSA state and capture default copy.");
}
'''
with tempfile.TemporaryDirectory() as td:
 p=Path(td)/'t.c';p.write_text(head+fns+'\n'+main);b=Path(td)/'t'
 subprocess.run(['cc','-std=c11','-Wall','-Werror','-Wno-unused-parameter','-Wno-unused-function','-fsanitize=undefined','-fno-sanitize-recover=all',str(p),'-o',str(b)],check=True)
 subprocess.run([str(b)],check=True)
