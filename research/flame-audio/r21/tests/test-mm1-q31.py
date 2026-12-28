#!/usr/bin/env python3
"""Host wire test of the real q6asm OPEN/FMT builders: python test_mm1_q31.py q6asm.c /path/to/flame_native_contract.h q6asm-dai.c. No device or privileged call."""
import tempfile, subprocess, re, sys
from pathlib import Path
src=Path(sys.argv[1]).read_text()
dai=Path(sys.argv[3]).read_text()
hal=Path(sys.argv[2]).resolve()
def fun(name):
    m=re.search(r'^(?:static bool|int) '+name+r'\(',src,re.M)
    start=m.start(); end=src.index('\n}',start)+2;return src[start:end]
def stru(name):
    return re.search(r'^struct '+name+r' \{.*?\} __packed;',src,re.M|re.S).group(0)
parts=['''#include <stdint.h>
#include <stdlib.h>
#include <stdbool.h>
#include <stdio.h>
#include <string.h>
#include <errno.h>
#include <assert.h>
#include <sound/compress_params.h>
#include "flame_native_contract.h"
typedef uint8_t u8;typedef uint16_t u16;typedef uint32_t u32;
#define __packed __attribute__((packed))
#define GFP_KERNEL 0
#define kzalloc(n,f) calloc(1,n)
#define kfree free
#define dev_err(...) ((void)0)
#define BIT(n) (1U<<(n))
#define PCM_MAX_NUM_CHANNEL 8
#define MSM_FRONTEND_DAI_MULTIMEDIA1 0
#define FORMAT_LINEAR_PCM 0
#define APR_HDR_SIZE sizeof(struct apr_hdr)
struct apr_hdr {uint16_t hdr_field,pkt_size;uint8_t src_svc,src_domain;uint16_t src_port;uint8_t dest_svc,dest_domain;uint16_t dest_port;uint32_t token,opcode;}__packed;
struct apr_pkt {struct apr_hdr hdr;unsigned char payload[];};
struct fm_profile {unsigned app, bits,asm_top;};
struct audio_client {const struct fm_profile *normal_media,*media;int session,io_mode;};
static unsigned char rec[96];
static int sz,retcode;
static void q6asm_add_hdr(struct audio_client *ac,struct apr_hdr *h,unsigned n,bool c,unsigned s){h->pkt_size=n;}
static int q6asm_ac_send_cmd_sync(struct audio_client *ac,struct apr_pkt *p){sz=p->hdr.pkt_size;assert(sz<=sizeof(rec));memcpy(rec,p,sz);return retcode;}
static int q6dsp_map_channels(u8 *m,int n){if(n!=2)return -EINVAL;m[0]=1;m[1]=2;return 0;}
''']
parts.append('\n'.join(re.findall(r'^#define ASM_[^\n]+',src,re.M)))
for name in ['asm_data_cmd_media_fmt_update_v2','asm_multi_channel_pcm_fmt_blk_v2','asm_multi_channel_pcm_fmt_blk_v4','asm_stream_cmd_open_write_v3']:
    if f'struct {name} {{' in src:parts.append(stru(name))
if 'static bool flame_asm_uses_q23' in src:parts.append(fun('flame_asm_uses_q23'))
parts += [fun('q6asm_open_write'),fun('q6asm_media_format_block_multi_ch_pcm')]
def daifn(name):
    m=re.search(r'^static (?:bool|int) '+name+r'\(',dai,re.M)
    return dai[m.start():dai.index('\n}',m.start())+2]
parts.append(r"""
struct snd_soc_component {int unused;};
struct fake_driver {int id;};
struct fake_cpu {struct fake_driver *driver;};
struct fake_rtd {struct fake_cpu *cpu;};
struct q6asm_dai_rtd {unsigned pcm_size,periods,bits_per_sample;};
struct snd_pcm_runtime {struct q6asm_dai_rtd *private_data;};
struct snd_pcm_substream {struct snd_pcm_runtime *runtime;struct fake_rtd *rtd;int stream;};
struct snd_pcm_hw_params {int format,bytes,periods;};
static bool floral;
#define IS_ENABLED(x) (x)
#define of_machine_is_compatible(s) (floral && !strcmp(s,"google,floral-sm8150"))
#define snd_soc_substream_to_rtd(s) ((s)->rtd)
#define snd_soc_rtd_to_cpu(r,i) ((r)->cpu)
#define params_buffer_bytes(p) ((p)->bytes)
#define params_periods(p) ((p)->periods)
#define params_format(p) ((p)->format)
#define SNDRV_PCM_STREAM_PLAYBACK 0
#define SNDRV_PCM_FORMAT_S16_LE 2
#define SNDRV_PCM_FORMAT_S24_LE 6
#define SNDRV_PCM_FORMAT_S32_LE 10
#define fallthrough __attribute__((fallthrough))
""")
parts.extend(daifn(n) for n in ['q6asm_flame_mm1_q31','q6asm_dai_hw_params'])
parts.append(r"""
static int u16at(unsigned pos){return rec[pos] | rec[pos+1]<<8;}
static unsigned u32at(unsigned pos){return u16at(pos) | (unsigned)u16at(pos+2)<<16;}
static void packets(struct audio_client *a, int bits) {
 assert(!q6asm_open_write(a,1,FORMAT_LINEAR_PCM,0,bits,0));
 assert(sz==36 && u32at(16)==0x10db3 && u16at(26)==bits && u32at(32)==0x10da5);
 assert(!q6asm_media_format_block_multi_ch_pcm(a,1,48000,2,NULL,bits));
 assert(sz==44 && u32at(16)==0x10d98 && u32at(20)==20);
 assert(u16at(24)==2 && u16at(26)==bits && u32at(28)==48000);
 assert(u16at(32)==1 && u16at(34)==0 && rec[36]==1 && rec[37]==2);
 for(int i=38;i<44;i++) assert(rec[i]==0);
}
int main(void) {
 static const uint32_t limits[]={0,1,0x7fffff,0x800000,0xffffff,0x400000};
 struct fm_profile deep={69940,24,0x1000ffff},fast={69936,16,0x1000ffff};
 struct audio_client a={.normal_media=&deep,.session=1};
 struct fake_driver dr={0};struct fake_cpu cpu={&dr};struct fake_rtd rd={&cpu};
 struct q6asm_dai_rtd prtd={0};struct snd_pcm_runtime rt={&prtd};
 struct snd_pcm_substream sub={&rt,&rd,0};struct snd_pcm_hw_params hw={SNDRV_PCM_FORMAT_S32_LE,7680*4,4};
 floral=true;
 assert(!q6asm_dai_hw_params(NULL,&sub,&hw));assert(prtd.pcm_size==30720 && prtd.periods==4 && prtd.bits_per_sample==24);
 packets(&a,prtd.bits_per_sample);
 for(unsigned i=0;i<65536;i++){
    uint32_t w=i<6?limits[i]:(0x9e3779b9U*i)&0xffffffu;uint32_t w2=w^0xffffffu;
    uint8_t in[6],out[8];
    for(int j=0;j<3;j++){in[j]=w>>(8*j);in[3+j]=w2>>(8*j);}
    assert(!flame_native_s24_to_q31(in,6,out,8));assert(!out[0]&&!out[4]);
    for(int j=0;j<2;j++){uint32_t u=j?w2:w;
        int32_t expected=(u&0x800000u)?(int32_t)(u|0xff000000u):(int32_t)u;
        int32_t actual;memcpy(&actual,out+4*j,4);
        assert((int64_t)actual==(int64_t)expected*256);
        assert((actual/256)==expected);
    }
    if(!i){assert(flame_native_s24_to_q31(in,5,out,8)==-EINVAL);
           assert(flame_native_s24_to_q31(in,6,out,7)==-EINVAL);}
 }
 dr.id=4;assert(q6asm_dai_hw_params(NULL,&sub,&hw)==-EINVAL);
 hw.format=SNDRV_PCM_FORMAT_S16_LE;assert(!q6asm_dai_hw_params(NULL,&sub,&hw));assert(prtd.bits_per_sample==16);
 a.normal_media=&fast;a.session=5;packets(&a,prtd.bits_per_sample);
 dr.id=0; hw.format=SNDRV_PCM_FORMAT_S32_LE;sub.stream=1;assert(q6asm_dai_hw_params(NULL,&sub,&hw)==-EINVAL);
 hw.format=SNDRV_PCM_FORMAT_S24_LE;assert(!q6asm_dai_hw_params(NULL,&sub,&hw));assert(prtd.bits_per_sample==24);
 sub.stream=0; floral=false;hw.format=SNDRV_PCM_FORMAT_S32_LE;assert(q6asm_dai_hw_params(NULL,&sub,&hw)==-EINVAL);
 retcode=-EIO;assert(q6asm_open_write(&a,1,FORMAT_LINEAR_PCM,0,24,0)==-EIO);
 assert(q6asm_media_format_block_multi_ch_pcm(&a,1,48000,2,NULL,24)==-EIO);
 puts("PASS real HAL conversion, real q6asm_dai_hw_params, real kernel OPEN/FMT payloads; 65536 stereo vectors (Q31), MM5, capture, non-Flame; errors preserved");
}
""")
assert 'runtime->hw.formats |= SNDRV_PCM_FMTBIT_S32_LE;' in dai and 'dai_drv->playback.formats |= SNDRV_PCM_FMTBIT_S32_LE;' in dai
assert 'snd_pcm_hw_constraint_msbits(runtime, 0, 32, 24)' in dai
with tempfile.TemporaryDirectory() as d:
 p=Path(d);(p/'test.c').write_text('\n'.join(parts))
 subprocess.run(['cc','-std=gnu11','-O2','-Wall','-Werror','-DCONFIG_SND_SOC_QDSP6_FLAME_RESEARCH=1','-DCONFIG_SND_SOC_QDSP6_FLAME_AVCS_V3_FACTORY=1','-I'+str(hal.parent),str(p/'test.c'),'-o',str(p/'test')],check=True)
 subprocess.run([str(p/'test')],check=True,cwd=p)
