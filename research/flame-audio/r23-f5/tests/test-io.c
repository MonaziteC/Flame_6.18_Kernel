#define _GNU_SOURCE
#include <assert.h>
#include <stdint.h>
#include <sys/types.h>
#include <sys/stat.h>
#include <sys/wait.h>
#include <sys/xattr.h>
#include <unistd.h>
#include <sys/syscall.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <stddef.h>
#include <stdbool.h>
#include <string.h>
#include <errno.h>
#include <limits.h>
#include <time.h>
#define STAGE_PROP "test.stage"
static const char*subject="u:object_r:vendor_flame_audio_hal_pidfile:s0";
static const char*payload="806";static mode_t mode=S_IFREG|0600;static int nlink_=1,uid_=0,gid_=0,rrsize=0;static bool nul=true;
static int fake_open(const char*p,int f){assert(!strcmp(p,"/dev/flame-audio-hal-owner.pid"));assert((f&(O_CLOEXEC|O_NOFOLLOW|O_NONBLOCK))==(O_CLOEXEC|O_NOFOLLOW|O_NONBLOCK));return 4000;}
static ssize_t fake_xattr(int fd,const char*k,void*out,size_t cap){assert(fd==4000&&!strcmp(k,"security.selinux"));size_t n=strlen(subject)+nul;assert(cap>n);memcpy(out,subject,n);return (ssize_t)n;}
static int fake_fstat(int f, struct stat*s){assert(f==4000);memset(s,0,sizeof(*s));s->st_mode=mode;s->st_uid=uid_;s->st_gid=gid_;s->st_nlink=nlink_;s->st_size=strlen(payload)+rrsize;return 0;}
static ssize_t fake_read(int f,void*out,size_t cap){assert(f==4000);size_t n=strlen(payload);assert(n<cap);memcpy(out,payload,n);return n;}
static int fake_close(int fd){if(fd!=4000)return close(fd);return 0;}
int __system_property_get(const char*k,char*v){assert(!strcmp(k,STAGE_PROP));strcpy(v,"verified_hold");return strlen(v);}
int __system_property_set(const char*k,const char*v){assert(k&&v);return 0;}
#define open fake_open
#define fgetxattr fake_xattr
#define fstat fake_fstat
#define read fake_read
#define close fake_close
#include "after/flame_recovery_io.h"
#undef close
int main(void){
assert(fl_authority()==806);nul=false;assert(fl_authority()==806);subject="u:object_r:vendor_flame_audio_pidfile:s0";assert(fl_authority()<0);subject="u:object_r:vendor_flame_audio_hal_pidfile:s0";
payload="806\n";assert(fl_authority()==806);payload="806\n1";assert(fl_authority()<0);payload="0";assert(fl_authority()<0);payload="2";assert(fl_authority()==2);mode=S_IFREG|0666;assert(fl_authority()<0);mode=S_IFCHR|0600;assert(fl_authority()<0);mode=S_IFREG|0600;nlink_=2;assert(fl_authority()<0);nlink_=1;gid_=1;assert(fl_authority()<0);gid_=0;uid_=1;assert(fl_authority()<0);uid_=0;rrsize=1;assert(fl_authority()<0);
assert(fl_parse("0")==0&&fl_parse("")==0&&fl_parse("000")<0&&fl_parse("2147483648")<0&&fl_parse("99")==99);
assert(fl_stage("verified_hold"));assert(!fl_stage("ready"));assert(!fl_transition("ready","blocked"));assert(fl_transition("verified_hold","blocked"));assert(fl_prop_pid(STAGE_PROP)<0);
pid_t c=fork();assert(c>=0);if(!c){for(;;)pause();}int fd=fl_pidfd(c);assert(fd>=0&&fl_alive(fd)==1);assert(kill(c,SIGTERM)==0);int st;assert(waitpid(c,&st,0)==c);assert(fl_alive(fd)==0);fl_close(fd);assert(fl_now()>0);fl_pause();puts("PASS PIDfile metadata: genuine label with/without NUL, old/wrong label, DAC/type/nlink/ownership, torn contents, strict PID parsing & real Linux child pidfd live/death. Host only.");
}
