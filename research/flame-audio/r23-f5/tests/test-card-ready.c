#define _GNU_SOURCE 1
#include <assert.h>
#include <stdio.h>
#include <stdbool.h>
#include <string.h>
#include <sys/stat.h>
#include <sys/sysmacros.h>
#include <stdlib.h>
/* No real filesystem/device probes under unit tests. */
static int fail_mode, owner_calls;
static bool oneline(const char *path,const char *expect,bool prefix){
    assert(!prefix);
    if(strstr(path,"flame_r9_stage")) return fail_mode!=1 && !strcmp(expect,"7");
    if(strstr(path,"flame_r9_errno")) return fail_mode!=2 && !strcmp(expect,"0");
    if(strstr(path,"normal_init")) return fail_mode!=3 && !(fail_mode==4 && ++owner_calls>=2) && !strcmp(expect,"unarmed");
    if(strstr(path,"/id")) return fail_mode!=5 && !strcmp(expect,"GooglePixel4");
    if(strstr(path,"/dev")) return fail_mode!=6 && !strcmp(expect,strstr(path,"/sound/card0/")?"116:8":"10:8");
    assert(0); return false;
}
static char *fake_realpath(const char *path,char *out){
    if(fail_mode==7)return NULL;
    const char *p=strrchr(path,'/'); assert(p); ++p;
    const char *prefix=strstr(path,"/misc/")?"/sys/devices/platform/sound/misc/":"/sys/devices/platform/sound/sound/card0/";
    if(!strcmp(p,"card0"))strcpy(out,"/sys/devices/platform/sound/sound/card0");
    else sprintf(out,"%s%s",prefix,p);
    return out;
}
static unsigned stat_count;
static int fake_lstat(const char *path,struct stat*s){
    if(fail_mode==8 && strstr(path,"pcmC0D42c")) return -1;
    memset(s,0,sizeof(*s));
    s->st_dev=1; s->st_ino=(fail_mode==10 && (++stat_count%2)==0)?21:20;
    s->st_mode=(fail_mode==9 ? S_IFLNK:S_IFCHR)|0660;
    s->st_uid=1000;s->st_gid=1005;
    s->st_rdev=makedev(strstr(path,"/snd/")?116:10,fail_mode==11?999:8);
    if(fail_mode==12)s->st_mode|=0002;
    if(fail_mode==13)s->st_gid=0;
    return 0;
}
#define realpath fake_realpath
#define lstat fake_lstat
#include "flame_card_ready.h"
int main(void){
    assert(flame_card_ready());
    for(fail_mode=1;fail_mode<=11;fail_mode++){owner_calls=0;stat_count=0;assert(!flame_card_ready());}
    for(fail_mode=12;fail_mode<=13;fail_mode++)assert(!flame_card_ready());
    puts("metadata gate: good+13 negative fixtures PASS (no actual opens/ioctl)");
}
