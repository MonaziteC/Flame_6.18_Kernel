#!/usr/bin/env python3
"""Execute actual R13 mixer/owner binding functions against host-only fault injection.
No device, genuine factory bytes, DSP or real DMA. The local DMA implementation
has independent compiled test_lifecycle.py coverage.
"""
from pathlib import Path
import subprocess,sys,tempfile
assert len(sys.argv)==2,'usage: test_r13_media.py <integrated R13 ACK tree>'
p=Path(sys.argv[1])/'sound/soc/qcom/qdsp6'
media=(p/'flame-media.c').read_text();core=(p/'q6core.c').read_text()
assert core.count('apr_send_pkt(')==1 and 'fl_avcs_xfer(' not in core
assert all(x not in media for x in ('Flame AVCS R12','q6core_flame_register_mapped(', 'q6core_flame_require_adsp_ready(', 'apr_send_pkt(', 'q6asm_open_write(', 'q6adm_open(', 'q6afe_flame_static_prepare(', 'q6core_flame_global_ack_ticket('))
pre=r'''
#include <stdint.h>
#include <stdbool.h>
#include <stdlib.h>
#include <stdio.h>
#include <string.h>
#include <assert.h>
#include <errno.h>
#include <limits.h>
#define CONFIG_SND_SOC_QDSP6_FLAME_CALIBRATION_DMA 1
#define FM_VERSION 13
#define FM_GLOBAL_SIZE 39588
#define FLAME_ACDB_TOPOLOGY_V3_BYTES 4060
#define FLAME_TOPOLOGY_INSTANCE_V3 1
#define FLAME_TOPOLOGY_ADM 1
#define FLAME_TOPOLOGY_ASM 2
#define FLAME_TOPOLOGY_AFE_RX 4
#define FLAME_TOPOLOGY_AFE_TX 8
#define GFP_KERNEL 0
#define EPROBE_DEFER 517
#define DL_FLAG_AUTOREMOVE_CONSUMER 1
#define ERR_PTR(e) ((void*)(intptr_t)(e))
#define PTR_ERR_OR_ZERO(p) ((uintptr_t)(p)>=(uintptr_t)-4095?(int)(intptr_t)(p):0)
typedef uint32_t u32;
struct device_node{int refs;};
struct device{struct device *parent;struct device_node *of_node;int refs;};
struct platform_device{struct device dev;};
struct device_link{struct device *consumer,*supplier;};
struct flame_core_cal_dma{int x;};
struct snd_soc_card{struct device *dev;};
struct apr_device{struct device dev;};
struct firmware{const void *data;size_t size;};
struct flame_global_blob{const void *data;size_t size;};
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
static struct mutex* flame_audio_provider_pair_lock(void*p){(void)p;return &pair_lock;}
static void snd_soc_dpcm_mutex_lock(void*c){(void)c;}
static void snd_soc_dpcm_mutex_unlock(void*c){(void)c;}
#define dev_info(d,...) ((void)(d), printf(__VA_ARGS__))
#define kzalloc(n,flags) calloc(1,n)
#define vfree(p) free(p)
#define kfree_sensitive(p) free(p)
'''
enums=media[media.index('enum fm_field {'):media.index('struct flame_media {')]
stubs=r'''
struct flame_media{struct snd_soc_card*card;void*pair;struct flame_core_cal_dma *cal_dma;int calibration_error;struct device *stream,*routing;void *top,*bottom;struct mutex lock;int report[F_N],attempts,binding_error;bool frozen;};
static struct device_node cardnode,node;
static struct device bus,streamparent={.parent=&bus},stream={.parent=&streamparent},routing={.parent=&streamparent},carddev={.of_node=&cardnode};
static struct apr_device afe={.dev={.parent=&bus}};
static struct snd_soc_card card={.dev=&carddev};
static struct platform_device caldev;
static struct device_link cal_link;
static struct flame_core_cal_dma cal;
static int phase,selector_calls,local_calls,closes,files,preflights,bind_calls;
static int fm_files_check(struct fm_profile*p,int mode,void**global,int*step){assert(mode==1);files++;p->bits=16;*global=calloc(1,FM_GLOBAL_SIZE);*step=7;return phase==7?-EINVAL:0;}
static int flame_audio_provider_pair_view_locked(void*pair,struct flame_audio_provider_view*v){(void)pair;v->afe=&afe;v->core=&afe;return phase==8?-ENODEV:0;}
static bool q6afe_instance_id_pcm_active(struct snd_soc_card*c){(void)c;return phase==9;}
static int cs35l36_flame_output_preflight(void*c,void*a,void*b){(void)c;(void)a;(void)b;preflights++;return phase==11?-EIO:0;}
static int cs35l36_flame_output_close(void*c,void*a,void*b){(void)c;(void)a;(void)b;closes++;return phase==12||(phase==28&&closes==2)?-EIO:0;}
static int flame_global_topology_select(const void*g,size_t n,int v,struct flame_global_blob*b,u32*c){assert(g&&n==FM_GLOBAL_SIZE&&v==1&&pair_lock.held&&closes==1&&preflights==1);selector_calls++;b->data=g;b->size=phase==46?1304:4060;*c=phase==47?11:15;return phase==41?-EINVAL:0;}
static int flame_core_cal_dma_check_local_locked(struct flame_core_cal_dma*m,const struct firmware*f){assert(m==&cal&&f->data&&f->size==FM_GLOBAL_SIZE&&selector_calls==1&&pair_lock.held&&closes==1);local_calls++;return phase==43?-EIO:0;}
static int of_property_count_u32_elems(struct device_node*n,const char*k){assert(n==&cardnode&&!strcmp(k,"google,calibration-owner"));return phase==50?2:1;}
static struct device_node*of_parse_phandle(struct device_node*n,const char*k,int idx){assert(n==&cardnode&&!strcmp(k,"google,calibration-owner")&&!idx);if(phase==51)return NULL;node.refs++;return &node;}
static bool of_device_is_available(struct device_node*n){assert(n==&node&&n->refs);return phase!=52;}
static bool of_device_is_compatible(struct device_node*n,const char*k){assert(n==&node&&n->refs&&!strcmp(k,"google,flame-audio-calibration"));return phase!=53;}
static void of_node_put(struct device_node*n){assert(n==&node&&n->refs>0);n->refs--;}
static struct platform_device*of_find_device_by_node(struct device_node*n){assert(n==&node&&n->refs);if(phase==54)return NULL;caldev.dev.refs++;return &caldev;}
static bool device_is_bound(struct device*d){assert(d==&caldev.dev&&d->refs);return phase!=55;}
static struct device_link*device_link_add(struct device*c,struct device*s,int flags){assert(c==&carddev&&s==&caldev.dev&&flags==DL_FLAG_AUTOREMOVE_CONSUMER);cal_link.consumer=c;cal_link.supplier=s;return phase==56?NULL:&cal_link;}
static bool flame_provider_link_bound(struct device*c,struct device*s,struct device_link*l){assert(c==&carddev&&s==&caldev.dev);return l!=NULL&&phase!=57;}
static struct flame_core_cal_dma*flame_core_cal_dma_bind(void*p,struct device*c,struct device*s,struct device_link*l){assert(p==&card&&c==&carddev&&s==&caldev.dev&&l==&cal_link);bind_calls++;return phase==58?ERR_PTR(-EXDEV):&cal;}
static void put_device(struct device*d){assert(d==&caldev.dev&&d->refs>0);d->refs--;}
'''
bodies=media[media.index('static int fm_transaction('):media.index('static int fm_info(')]+media[media.index('static int fm_put('):media.index('static const struct snd_kcontrol_new fm_controls[]')]+media[media.index('static int fm_bind_calibration_owner('):media.index('struct flame_media *flame_media_bind(')]
main=r'''
static void test_one(int fail){
 struct flame_media m={.card=&card,.stream=&stream,.routing=&routing,.cal_dma=&cal};
 struct snd_kcontrol k={.owner=&m};struct snd_ctl_elem_value value={.value.integer.value={1}};
 int ret;phase=fail;files=preflights=closes=selector_calls=local_calls=0;
 if(fail==42)m.calibration_error=-EPROBE_DEFER;
 if(fail==44)m.cal_dma=NULL;
 ret=fm_put(&k,&value);
 assert(m.frozen&&m.attempts==1&&files==1&&!m.lock.held&&!pair_lock.held);
 assert(m.report[F_VERSION]==13&&m.report[F_COUNT]==1&&m.report[F_MODE]==1&&m.report[F_FROZEN]==1);
 assert(m.report[F_ASM_CLOSE]==0&&m.report[F_ADM_CLOSE]==0);
 if(!fail){int expected[F_N]={13,1,1,45,95,16,15,0,0,2,2,0,1};assert(ret==-EOPNOTSUPP&&!memcmp(m.report,expected,sizeof expected)&&selector_calls==1&&local_calls==1&&closes==2);}
 else {assert(ret<0&&m.report[F_ERROR]>0);assert(m.report[F_STEP]==(fail==28?45:fail==44?42:fail==46||fail==47?41:fail));
  assert(m.report[F_SESSION]==(fail==28?2:0));
  if(fail<=12)assert(!selector_calls&&!local_calls);
  if(fail==41||fail==46||fail==47)assert(selector_calls==1&&!local_calls&&!m.report[F_FLAGS]);
  if(fail==42||fail==44)assert(selector_calls==1&&!local_calls&&m.report[F_FLAGS]==15);
  if(fail==43)assert(local_calls==1&&m.report[F_FLAGS]==15);
  if(fail==28)assert(m.report[F_GATE]>1000&&local_calls==1);
 }
 int old=local_calls;assert(fm_put(&k,&value)==-EIO&&local_calls==old&&m.attempts==1);
 value.value.integer.value[0]=2;assert(fm_put(&k,&value)==-EINVAL&&local_calls==old&&m.attempts==1);
}
static void test_bind(int fail){struct flame_media m={.card=&card,.pair=&card};phase=fail;bind_calls=0;assert(!node.refs&&!caldev.dev.refs);int ret=fm_bind_calibration_owner(&m);assert(!node.refs&&!caldev.dev.refs);
 if(!fail){assert(ret==0&&m.cal_dma==&cal&&bind_calls==1);}else{assert(ret<0&&!m.cal_dma&&bind_calls==(fail==58));}}
int main(void){int fails[]={0,7,8,9,11,12,28,41,42,43,44,46,47};for(int i=0;i<sizeof(fails)/sizeof(fails[0]);i++)test_one(fails[i]);puts("PASS actual R13 local control: 13 success/fault cases, repeat and obsolete-mode rejection");test_bind(0);for(int i=50;i<=58;i++)test_bind(i);puts("PASS actual managed-link owner entry: 10 cases, exact OF and balanced refs");}
'''
with tempfile.TemporaryDirectory(prefix='flame-r13-media-') as td:
 f=Path(td)/'media.c';f.write_text(pre+enums+stubs+bodies+main);o=Path(td)/'test'
 subprocess.run(['cc','-Wall','-Werror','-fsanitize=undefined','-fno-sanitize-recover=all',str(f),'-o',str(o)],check=True);subprocess.run([str(o)],check=True)
print('PASS no R12 control, direct DSP transaction, obsolete ticket, or AFE/ASM/ADM path')
