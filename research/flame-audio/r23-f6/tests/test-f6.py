#!/usr/bin/env python3
"""Real F6 scanner and parser extracted from its production C, host-injected
kernel inventory and tinyalsa responses. No physical audio/DSP operations."""
from pathlib import Path
import subprocess,tempfile,difflib
import sys
f6=Path(sys.argv[1]).resolve()
s=(f6/'hal/audio_extn/utils.c').read_text();code=s[s.index('static bool flame_control_absent'):s.index('void audio_extn_utils_close_snd_mixer(')]
C=r'''
#define _GNU_SOURCE
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdbool.h>
#include <errno.h>
#include <limits.h>
#include <assert.h>
#include <sys/stat.h>
#define PROPERTY_VALUE_MAX 92
#define RETRY_US 1000000
#define RETRY_NUMBER 40
#define MAX_SND_CARD 8
#define ALOGI(...) ((void)0)
#define ALOGD(...) ((void)0)
#define ALOGE(...) ((void)0)
struct mixer {const char* name;};
static const char *empty="--- no soundcards ---\n";
static const char *real0=" 0 [GooglePixel4   ]: sm8150 - Google-Pixel-4\n                      Google-Pixel-4\n";
static const char *foreign0=" 0 [USB            ]: USB-Audio - USB Headset\n                      Existing USB card\n";
static const char *real31="31 [GooglePixel4   ]: sm8150 - Google-Pixel-4\n                      Google-Pixel-4\n";
static const char *foreign_then_real=" 0 [USB            ]: USB-Audio - USB Headset\n                      Existing USB card\n 7 [GooglePixel4   ]: sm8150 - Google-Pixel-4\n                      Google-Pixel-4\n";
static const char *badid=" 0 [WrongID        ]: sm8150 - Google-Pixel-4\n                      Google-Pixel-4\n";
static const char *badname=" 0 [GooglePixel4   ]: sm8150 - Unexpected\n                      Unexpected\n";
static const char *baddriver=" 0 [GooglePixel4   ]: other - Google-Pixel-4\n                      Google-Pixel-4\n";
static const char *duplicate=" 0 [GooglePixel4   ]: sm8150 - Google-Pixel-4\n                      Google-Pixel-4\n 1 [GooglePixel4   ]: sm8150 - Google-Pixel-4\n                      Google-Pixel-4\n";
static const char *dupcard=" 0 [USB            ]: USB-Audio - USB Headset\n                      USB\n 0 [GooglePixel4   ]: sm8150 - Google-Pixel-4\n                      Google-Pixel-4\n";
static const char *outofrange="32 [USB            ]: USB-Audio - USB Headset\n                      USB\n";
static const char *badheader="oops not a kernel cards listing\n";
static const char *truncated=" 0 [GooglePixel4   ]: sm8150 - Google-Pixel-4\n";
static const char *badcontinuation=" 0 [USB            ]: USB-Audio - USB Headset\n<bad longname>\n";
static int opens,sleeps,inventory_reads,hw_tries,closes,stat_calls,scenario;
static bool product_flame=true;
static struct mixer good={"Google-Pixel-4"},foreign={"foreign"};
static int property_get(const char *k,char *buf,const char *d) {assert(!strcmp(k,"ro.product.vendor.device"));strcpy(buf,product_flame?"flame":d);return strlen(buf);}
static bool flame_native_name(const char *s){return s&&!strcmp(s,"Google-Pixel-4");}
static FILE *mocked_fopen(const char *p,const char *mode){assert(!strcmp(p,"/proc/asound/cards")&&!strcmp(mode,"re"));inventory_reads++;const char *v=empty;switch(scenario){case 0:v=empty;break;case 1:v=foreign0;break;case 2:v=inventory_reads>=6?real0:foreign0;break;case 3:v=inventory_reads==2?real0:empty;break;case 4:v=real0;break;case 5:v=real0;break;case 6:return NULL;case 7:v=badid;break;case 8:v=real31;break;case 9:v=foreign_then_real;break;case 10:v=inventory_reads==2?real0:empty;break;case 11:v=real0;break;case 12:v=inventory_reads==1?badheader:empty;break;case 13:v=inventory_reads>=11?foreign_then_real:foreign0;break;default:abort();}return fmemopen((void*)v,strlen(v),"r");}
#define fopen mocked_fopen
static int mocked_usleep(unsigned us){assert(us==RETRY_US);sleeps++;return 0;}
#define usleep mocked_usleep
static int mocked_lstat(const char*p,struct stat*st){(void)p;(void)st;stat_calls++;errno=ENOENT;return -1;}
#define lstat mocked_lstat
static struct mixer *mixer_open(unsigned card){opens++;switch(scenario){case 2:return card==0?&good:NULL;case 4:return NULL;case 5:return card==0?&good:NULL;case 7:return card==0?&good:NULL;case 8:return card==31?&good:NULL;case 9:return card==7?&good:NULL;case 10:return card==0?&foreign:NULL;case 11:return card==0?(opens>2?&good:&foreign):NULL;case 13:return card==7?&good:NULL;default:return NULL;}}
static const char *mixer_get_name(struct mixer *m){assert(m);return m->name;}
static void mixer_close(struct mixer *m){assert(m);closes++;}
static void *hw_info_init(const char *name){assert(flame_native_name(name));hw_tries++;return scenario==5?NULL:(void*)1;}
static void hw_info_deinit(void *v){assert(v==(void*)1);}
__attribute__((visibility("hidden"))) int audio_extn_utils_open_snd_mixer_reason(struct mixer **,bool *);
'''+code+r'''
static int parse(const char *v){FILE*f=fmemopen((void*)v,strlen(v),"r");assert(f);int r=flame_registered_target_stream(f);fclose(f);return r;}
static void reset(int n){scenario=n;opens=sleeps=inventory_reads=hw_tries=closes=stat_calls=0;product_flame=true;}
int main(void){
 assert(parse(empty)==-ENOENT&&parse(real0)==0&&parse(real31)==31&&parse(foreign0)==-ENOENT&&parse(foreign_then_real)==7);
 const char *malformed[]={badid,badname,baddriver,duplicate,dupcard,outofrange,badheader,truncated,badcontinuation," 0 [A]: x - y\n                      z\n--- no soundcards ---\n","","--- no soundcards ---","--- no soundcards ---\n--- no soundcards ---\n"," 0 [A]: x - y\n"};
 for(unsigned i=0;i<sizeof(malformed)/sizeof(*malformed);i++)assert(parse(malformed[i])<0&&parse(malformed[i])!=-ENOENT);
 assert(flame_registered_target_stream(NULL)!=-ENOENT);
 puts("20 real kernel cards parser groups PASS (exact header/ID/name/driver, foreign, high index, malformed, missing, duplicate, truncation)");
 struct mixer *m=NULL;bool absent=false;int r;
 reset(0);r=audio_extn_utils_open_snd_mixer_reason(&m,&absent);assert(r==-1&&absent&&!m&&inventory_reads==80&&sleeps==40&&opens==0);
 reset(1);r=audio_extn_utils_open_snd_mixer_reason(&m,&absent);assert(r==-1&&absent&&!m&&inventory_reads==80&&sleeps==40&&opens==0);
 reset(2);r=audio_extn_utils_open_snd_mixer_reason(&m,&absent);assert(r==0&&!absent&&m==&good&&opens==1&&inventory_reads==6&&hw_tries==1);
 reset(3);r=audio_extn_utils_open_snd_mixer_reason(&m,&absent);assert(r==-1&&!absent&&!m&&inventory_reads==80&&opens==1);
 reset(4);r=audio_extn_utils_open_snd_mixer_reason(&m,&absent);assert(r==-1&&!absent&&!m&&opens==40&&inventory_reads==80);
 reset(5);r=audio_extn_utils_open_snd_mixer_reason(&m,&absent);assert(r==-1&&!absent&&!m&&opens==40&&hw_tries==40&&closes==40);
 reset(6);r=audio_extn_utils_open_snd_mixer_reason(&m,&absent);assert(r==-1&&!absent&&!m&&opens==40*32&&inventory_reads==80);
 reset(7);r=audio_extn_utils_open_snd_mixer_reason(&m,&absent);assert(r==0&&!absent&&m==&good&&opens==1&&inventory_reads==1);
 reset(8);r=audio_extn_utils_open_snd_mixer_reason(&m,&absent);assert(r==31&&!absent&&m==&good&&opens==1);
 reset(9);r=audio_extn_utils_open_snd_mixer_reason(&m,&absent);assert(r==7&&!absent&&m==&good&&opens==1);
 reset(10);r=audio_extn_utils_open_snd_mixer_reason(&m,&absent);assert(r==-1&&!absent&&!m&&opens==1&&closes==1);
 reset(11);r=audio_extn_utils_open_snd_mixer_reason(&m,&absent);assert(r==0&&!absent&&m==&good&&opens==3&&closes==2&&hw_tries==1);
 reset(12);r=audio_extn_utils_open_snd_mixer_reason(&m,&absent);assert(r==-1&&!absent&&!m&&opens==32&&inventory_reads==80);
 reset(13);r=audio_extn_utils_open_snd_mixer_reason(&m,&absent);assert(r==7&&!absent&&m==&good&&opens==1&&inventory_reads==11);
 reset(0);product_flame=false;r=audio_extn_utils_open_snd_mixer_reason(&m,&absent);assert(r==-1&&absent&&!m&&stat_calls==640&&opens==320&&inventory_reads==0);
 reset(0);r=audio_extn_utils_open_snd_mixer(&m);assert(r==-1&&!m&&stat_calls==0&&opens==320&&inventory_reads==0);
 reset(0);absent=true;assert(audio_extn_utils_open_snd_mixer_reason(NULL,&absent)==-1&&!absent&&opens==0&&inventory_reads==0);
 puts("17 real scanner scenarios PASS (40x2 inventories, foreign cards, reused index, registration across samples, matching node/alloc failure, mismatch, fallback, generic ABI)");
 return 0;
}
'''
with tempfile.TemporaryDirectory() as d:
 p=Path(d)/'real-scan.c';p.write_text(C);exe=p.with_suffix('');subprocess.run(['cc','-std=gnu11','-O2','-Wall','-Wextra',str(p),'-o',str(exe)],check=True);subprocess.run([str(exe)],check=True)
