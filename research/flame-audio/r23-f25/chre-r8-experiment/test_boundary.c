/* SPDX-License-Identifier: BSD-3-Clause: stub native boundary only, no device. */
#define _GNU_SOURCE
#include <assert.h>
#include <stdio.h>
#include <stdarg.h>
#include <sys/stat.h>
#include <sys/xattr.h>
#include <fcntl.h>
#include <grp.h>
#include <signal.h>
#include <unistd.h>
#include <string.h>
#include "remote.h"
static int uid=1080,gid=3010,supp=1080,pr=1,node=1,label_ok=1,fd_ok=1,listener_live=1,real_suid=1,swapped=0,openrc,invrc,calls,alarmv,close_calls,runtime_alarm; 
static uid_t get_user(void){return uid;}
static gid_t get_group(void){return gid;}
static int get_groups(int n,gid_t *g){assert(n>=1);g[0]=supp;return 1;}
static int test_stat(const char *p,struct stat *s){assert(!strcmp(p,"/dev/fastrpc-sdsp"));memset(s,0,sizeof *s);s->st_mode=S_IFCHR|(node?0440:0400);s->st_uid=1000;s->st_gid=1080;s->st_ino=11;s->st_rdev=22;s->st_dev=33;return 0;}
static ssize_t test_label(char *b){const char*v=label_ok?"u:object_r:vendor_flame_sdsp_rpc_device:s0":"u:object_r:device:s0";memcpy(b,v,strlen(v));return strlen(v);}
static ssize_t test_lgetxattr(const char*p,const char*k,void*b,size_t n){assert(!strcmp(p,"/dev/fastrpc-sdsp")&&!strcmp(k,"security.selinux"));return test_label(b);}
static ssize_t test_fgetxattr(int fd,const char*k,void*b,size_t n){assert(fd==9);return test_label(b);}
static int test_fstat(int fd,struct stat*s){assert(fd==9);test_stat("/dev/fastrpc-sdsp",s);if(swapped)s->st_ino++;return 0;}
static int test_open(const char*p,int flags,...){assert(!strcmp(p,"/dev/fastrpc-sdsp")&&flags==(O_RDONLY|O_NONBLOCK|O_CLOEXEC|O_NOFOLLOW));return fd_ok?9:-1;}
static int test_close(int fd){assert(fd==9);close_calls++;return 0;}
static int test_sigaction(int n,const struct sigaction *a,struct sigaction *b){return 0;}
static int test_sigprocmask(int how,const sigset_t*a,sigset_t*b){return 0;}
static unsigned test_alarm(unsigned s){alarmv=(int)s;return 0;}
#define getuid get_user
#define geteuid get_user
#define getgid get_group
#define getegid get_group
#define getgroups get_groups
#define lstat test_stat
#define fstat test_fstat
#define lgetxattr test_lgetxattr
#define fgetxattr test_fgetxattr
#define open test_open
#define close test_close
#define sigaction(a,b,c) test_sigaction(a,b,c)
#define sigprocmask test_sigprocmask
#define alarm test_alarm
#include "flame_chre_boundary.c"
int __android_log_print(int l,const char *t,const char*f,...){return 0;}
int __system_property_get(const char*k,char*b){const char*v=!strcmp(k,"ro.product.vendor.device")?"flame":!strcmp(k,"vendor.flame.sensor.finish_stop_service")?(pr?"vendor.flame-ssc-wait":"vendor.sensors"):!strcmp(k,"vendor.flame.sensor.suid_observed")?(real_suid?"ready:r=ok,a=ok,g=ok":"timeout:r=ok,a=empty,g=ok"):!strcmp(k,"init.svc.vendor.sensors")?(listener_live?"running":"stopped"):pr?"1":"0";strcpy(b,v);return strlen(v);}
int flm_rpc_open(const char *s,remote_handle*h){calls++;if(openrc)return openrc;*h=!strcmp(s,C_STATIC)?258:0x1001;return 0;}
int flm_rpc_invoke(remote_handle h,uint32_t s,remote_arg*a){calls++;if(atomic_load(&phase)==C_RUNNING&&(s==C_TIME_SYNC||s==C_STOP)){assert(alarmv==6);runtime_alarm++;}return invrc;}
int flm_rpc_close(remote_handle h){calls++;return 0;}
#define reset() do{uid=1080;gid=3010;supp=1080;node=pr=label_ok=fd_ok=listener_live=real_suid=1;openrc=invrc=alarmv=calls=swapped=close_calls=runtime_alarm=0;atomic_store(&phase,C_OFF);atomic_store(&live,C_INVALID);}while(0)
int main(void){
 remote_handle h=0;reset();uid=1000;assert(remote_handle_open(C_STATIC,&h)&&h==C_INVALID&&calls==0);
 reset();gid=1080;assert(remote_handle_open(C_STATIC,&h)&&calls==0);
 reset();supp=1000;assert(remote_handle_open(C_STATIC,&h)&&calls==0);
 reset();pr=0;assert(remote_handle_open(C_STATIC,&h)&&calls==0);
 reset();node=0;assert(remote_handle_open(C_STATIC,&h)&&calls==0);
 reset();listener_live=0;assert(remote_handle_open(C_STATIC,&h)&&calls==0);
 reset();real_suid=0;assert(remote_handle_open(C_STATIC,&h)&&calls==0);
 reset();label_ok=0;assert(remote_handle_open(C_STATIC,&h)&&calls==0);
 reset();atomic_store(&phase,C_SELECTED);assert(flame_chre_open_device()==9);fd_ok=0;assert(flame_chre_open_device()<0);fd_ok=1;swapped=1;assert(flame_chre_open_device()<0&&close_calls==1);
 reset();openrc=-6;assert(remote_handle_open(C_STATIC,&h)==-6&&h==C_INVALID);
 reset();assert(remote_handle_open("adsp_default_listener",&h)&&calls==0);
 assert(remote_handle_open(C_MODULE,&h)&&calls==0);
 assert(!remote_handle_open(C_STATIC,&h)&&h==258&&alarmv==12);
 assert(remote_handle_open(C_STATIC,&h));
 listener_live=0;assert(remote_handle_open(C_MODULE,&h));listener_live=1;
 assert(!remote_handle_open(C_MODULE,&h)&&h==0x1001);
 remote_handle real=h;
 assert(remote_handle_open(C_MODULE,&h));
 uint32_t n=12;char b[4096]={0};remote_arg tx[2]={0};tx[0].buf.pv=&n;tx[0].buf.nLen=4;tx[1].buf.pv=b;tx[1].buf.nLen=n;
 assert(remote_handle_invoke(real,C_START,NULL)&&remote_handle_invoke(real,C_MONITOR,NULL));
 assert(remote_handle_invoke(0x7777,C_TIME_SYNC,tx));
 n=13;assert(remote_handle_invoke(real,C_TIME_SYNC,tx));n=12;
 listener_live=0;assert(remote_handle_invoke(real,C_TIME_SYNC,tx));listener_live=1;
 invrc=-9;assert(remote_handle_invoke(real,C_TIME_SYNC,tx)==-9&&atomic_load(&phase)==C_SELECTED);
 invrc=0;assert(!remote_handle_invoke(real,C_TIME_SYNC,tx)&&atomic_load(&phase)==C_SYNCED);
 assert(!remote_handle_invoke(real,C_MONITOR,NULL)&&atomic_load(&phase)==C_MONITORED);
 invrc=-7;assert(remote_handle_invoke(real,C_START,NULL)==-7&&alarmv==12);
 invrc=0;assert(!remote_handle_invoke(real,C_START,NULL)&&alarmv==0&&atomic_load(&phase)==C_RUNNING);
 assert(!remote_handle_invoke(real,C_TIME_SYNC,tx)&&alarmv==0&&runtime_alarm==1);
 invrc=-8;assert(remote_handle_invoke(real,C_TIME_SYNC,tx)==-8&&alarmv==0);invrc=0;
 remote_arg rx[3]={0};uint32_t out=0;n=sizeof b;rx[0].buf.pv=&n;rx[0].buf.nLen=4;rx[1].buf.pv=&out;rx[1].buf.nLen=4;rx[2].buf.pv=b;rx[2].buf.nLen=n;
 assert(!remote_handle_invoke(real,C_RX,rx));assert(remote_handle_invoke(real,0xa000000,NULL));
 n=sizeof b+1;assert(remote_handle_invoke(real,C_RX,rx));assert(!remote_handle_invoke(real,C_WAIT,NULL));
 assert(!remote_handle_invoke(real,C_STOP,NULL)&&alarmv==0&&runtime_alarm==3);assert(remote_handle_invoke(real,C_RX,rx));
 assert(!remote_handle_close(real));assert(remote_handle_close(real));
 puts("CHRE boundary positive sequence, actual delegated error/timeout retention, invalid identity/node/module/handle/scalar/length and stop cleanup PASS (fixture only)");
}
