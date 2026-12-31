/* SPDX-License-Identifier: BSD-3-Clause: stub native boundary only, no device. */
#define _GNU_SOURCE
#include <assert.h>
#include <stdio.h>
#include <stdarg.h>
#include <sys/stat.h>
#include <signal.h>
#include <unistd.h>
#include <string.h>
#include "remote.h"
static int uid=1080,pr=1,node=1,openrc,invrc,calls,alarmv; 
static unsigned get_user(void){return uid;}
static int test_stat(const char *p,struct stat *s){memset(s,0,sizeof *s);s->st_mode=S_IFCHR|(node?0440:0400);s->st_uid=1000;s->st_gid=1080;return 0;}
static int test_sigaction(int n,const struct sigaction *a,struct sigaction *b){return 0;}
static int test_sigprocmask(int how,const sigset_t*a,sigset_t*b){return 0;}
static unsigned test_alarm(unsigned s){alarmv=(int)s;return 0;}
#define getuid get_user
#define geteuid get_user
#define getgid get_user
#define getegid get_user
#define lstat test_stat
#define sigaction(a,b,c) test_sigaction(a,b,c)
#define sigprocmask test_sigprocmask
#define alarm test_alarm
#include "flame_chre_boundary.c"
int __android_log_print(int l,const char *t,const char*f,...){return 0;}
int __system_property_get(const char*k,char*b){const char*v=!strcmp(k,"ro.product.vendor.device")?"flame":pr?"1":"0";strcpy(b,v);return strlen(v);}
int flm_rpc_open(const char *s,remote_handle*h){calls++;if(openrc)return openrc;*h=!strcmp(s,C_STATIC)?258:0x1001;return 0;}
int flm_rpc_invoke(remote_handle h,uint32_t s,remote_arg*a){calls++;return invrc;}
int flm_rpc_close(remote_handle h){calls++;return 0;}
#define reset() do{uid=1080;node=pr=1;openrc=invrc=alarmv=calls=0;atomic_store(&phase,C_OFF);atomic_store(&live,C_INVALID);}while(0)
int main(void){
 remote_handle h=0;reset();uid=1000;assert(remote_handle_open(C_STATIC,&h)&&h==C_INVALID&&calls==0);
 reset();pr=0;assert(remote_handle_open(C_STATIC,&h)&&calls==0);
 reset();node=0;assert(remote_handle_open(C_STATIC,&h)&&calls==0);
 reset();openrc=-6;assert(remote_handle_open(C_STATIC,&h)==-6&&h==C_INVALID);
 reset();assert(remote_handle_open("adsp_default_listener",&h)&&calls==0);
 assert(remote_handle_open(C_MODULE,&h)&&calls==0);
 assert(!remote_handle_open(C_STATIC,&h)&&h==258&&alarmv==12);
 assert(remote_handle_open(C_STATIC,&h));
 assert(!remote_handle_open(C_MODULE,&h)&&h==0x1001);
 remote_handle real=h;
 assert(remote_handle_open(C_MODULE,&h));
 uint32_t n=12;char b[4096]={0};remote_arg tx[2]={0};tx[0].buf.pv=&n;tx[0].buf.nLen=4;tx[1].buf.pv=b;tx[1].buf.nLen=n;
 assert(remote_handle_invoke(real,C_START,NULL)&&remote_handle_invoke(real,C_MONITOR,NULL));
 assert(remote_handle_invoke(0x7777,C_TIME_SYNC,tx));
 n=13;assert(remote_handle_invoke(real,C_TIME_SYNC,tx));n=12;
 invrc=-9;assert(remote_handle_invoke(real,C_TIME_SYNC,tx)==-9&&atomic_load(&phase)==C_SELECTED);
 invrc=0;assert(!remote_handle_invoke(real,C_TIME_SYNC,tx)&&atomic_load(&phase)==C_SYNCED);
 assert(!remote_handle_invoke(real,C_MONITOR,NULL)&&atomic_load(&phase)==C_MONITORED);
 invrc=-7;assert(remote_handle_invoke(real,C_START,NULL)==-7&&alarmv==12);
 invrc=0;assert(!remote_handle_invoke(real,C_START,NULL)&&alarmv==0&&atomic_load(&phase)==C_RUNNING);
 remote_arg rx[3]={0};uint32_t out=0;n=sizeof b;rx[0].buf.pv=&n;rx[0].buf.nLen=4;rx[1].buf.pv=&out;rx[1].buf.nLen=4;rx[2].buf.pv=b;rx[2].buf.nLen=n;
 assert(!remote_handle_invoke(real,C_RX,rx));assert(remote_handle_invoke(real,0xa000000,NULL));
 n=sizeof b+1;assert(remote_handle_invoke(real,C_RX,rx));assert(!remote_handle_invoke(real,C_WAIT,NULL));
 assert(!remote_handle_invoke(real,C_STOP,NULL));assert(remote_handle_invoke(real,C_RX,rx));
 assert(!remote_handle_close(real));assert(remote_handle_close(real));
 puts("CHRE boundary positive sequence, actual delegated error/timeout retention, invalid identity/node/module/handle/scalar/length and stop cleanup PASS (fixture only)");
}
