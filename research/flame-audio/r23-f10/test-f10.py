#!/usr/bin/env python3
"""Host tests of the real F10 allocator routing and domain guard using mock devices."""
from pathlib import Path
import tempfile,subprocess,sys
s=(Path(sys.argv[1])/'sound/soc/qcom/qdsp6/q6asm-dai.c').read_text()
def fn(start):
 i=s.index(start)
 return s[i:s.index('\n}',i)+2]
c=r'''
#include <stdint.h>
#include <stdbool.h>
#include <errno.h>
#include <assert.h>
#include <stddef.h>
typedef uint64_t u64;
typedef uint32_t u32;
#define READ_ONCE(x) (x)
#define check_add_overflow __builtin_add_overflow
#define IS_ALIGNED(a,b) (((a)&((b)-1))==0)
#define SNDRV_DMA_TYPE_DEV 2
#define SNDRV_PCM_STREAM_PLAYBACK 0
#define FLAME_CAL_IOVA_START 0x10000000ULL
#define FLAME_CAL_IOVA_END 0x1fffefffULL
#define EPROBE_DEFER 517
struct device_node {int ok;};
struct device {u64 bus_dma_limit;struct device_node *of_node;};
struct snd_dma_buffer {struct {struct device *dev;int type;}dev;u64 addr,bytes;};
struct platform_device {struct device dev;};
struct snd_pcm_substream {struct snd_pcm_substream *next;struct device *owner;};
struct snd_soc_component {struct device *dev;};
struct snd_pcm {struct {struct snd_pcm_substream *substream;}streams[2];};
struct snd_soc_pcm_runtime {struct snd_soc_component *card;struct snd_pcm *pcm;};
static struct platform_device cal={{FLAME_CAL_IOVA_END,0}};
static int bound=1,fail,refs;
#define of_parse_phandle(n,p,i) (n)
#define of_device_is_compatible(n,s) ((n)->ok)
#define of_device_is_available(n) ((n)->ok)
#define of_find_device_by_node(n) (refs++,&cal)
#define of_node_put(n) ((void)0)
#define put_device(n) refs--
#define device_is_bound(n) bound
static int snd_pcm_set_fixed_buffer(struct snd_pcm_substream *s,int type,struct device *d,size_t bytes){
 assert(type==2&&bytes==524288);s->owner=d;return fail;
}
'''
c+=fn('static bool flame_pcm_domain_valid')+'\n'+fn('static int flame_pcm_fixed_buffers')
c+=r'''
int main(void){
 struct device_node node={1};
 struct device old={0,&node};
 struct snd_soc_component comp={&old};
 struct snd_pcm_substream a={0},b={&a},cap={0};
 struct snd_pcm pcm={{{&b},{&cap}}};
 struct snd_soc_pcm_runtime rtd={&comp,&pcm};
 assert(!flame_pcm_fixed_buffers(&comp,&rtd,524288));
 assert(a.owner==&cal.dev&&b.owner==&cal.dev&&cap.owner==&old&&!refs);
 fail=-ENOMEM;assert(flame_pcm_fixed_buffers(&comp,&rtd,524288)==-ENOMEM&&!refs);
 bound=0;assert(flame_pcm_fixed_buffers(&comp,&rtd,524288)==-EPROBE_DEFER&&!refs);
 node.ok=0;assert(flame_pcm_fixed_buffers(&comp,&rtd,524288)==-EXDEV&&!refs);
 old.of_node=NULL;assert(flame_pcm_fixed_buffers(&comp,&rtd,524288)==-ENODEV&&!refs);
 struct snd_dma_buffer buf={{&cal.dev,2},0x10000000,524288};
 #define valid() flame_pcm_domain_valid(&buf,&cal.dev,1,buf.addr|(1ULL<<32))
 assert(valid());
 assert(!flame_pcm_domain_valid(&buf,&old,1,0x110000000ULL));
 assert(!flame_pcm_domain_valid(&buf,&cal.dev,0,buf.addr));
 assert(!flame_pcm_domain_valid(&buf,&cal.dev,1,buf.addr));
 buf.addr=0xffd80000;assert(!valid());
 buf.addr=0x0ffff000;assert(!valid());
 buf.addr=0x10000001;assert(!valid());
 buf.addr=0x1ff7f000;assert(valid());
 buf.bytes++;assert(!valid());
 buf.bytes=0;assert(!valid());
 buf.bytes=524288;cal.dev.bus_dma_limit--;assert(!valid());
 buf.addr=UINT64_MAX-4095;assert(!valid());
}
'''
with tempfile.TemporaryDirectory() as d:
 exe=d+'/test'
 subprocess.run(['cc','-x','c','-std=c11','-fsanitize=undefined','-fno-sanitize-recover=all','-o',exe,'-'],input=c,text=True,check=True)
 subprocess.run([exe],check=True)
 print('PASS F10 allocation routing and DMA domain guard')
