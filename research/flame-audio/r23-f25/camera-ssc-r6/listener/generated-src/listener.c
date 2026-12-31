// SPDX-License-Identifier: BSD-3-Clause
// F25 R5 Android arm64, single SDSP process. libflame_chre_sdsp owns transport.
#include <stdint.h>
#include <stdbool.h>
#include <stddef.h>
extern int __system_property_get(const char*,char*),__system_property_set(const char*,const char*);
extern int __android_log_print(int,const char*,const char*,...);
extern int * __errno(void);
extern int strcmp(const char*,const char*),snprintf(char*,size_t,const char*,...);
extern unsigned getuid(void),geteuid(void),getgid(void),getegid(void),alarm(unsigned);
extern long readlink(const char*,char*,size_t);
extern int fcntl(int,int,...),eventfd_read(int,uint64_t*);
struct pfd {int fd;short events,revents;};
extern int poll(struct pfd*,unsigned,int);
extern int remote_handle_open(const char*,unsigned*),remote_handle_invoke(unsigned,unsigned,void*);
extern int flame_registry_ready(void);
extern unsigned flame_reverse_count(void);
extern void flame_io_snapshot(uint32_t v[9]);
extern int sigprocmask(int,const unsigned long*,unsigned long*);
extern void (*signal(int,void(*)(int)))(int);
#define PREFIX "'\":;./\\"
#define BASE "vendor.flame.sensor."
#define ACK BASE "listener_registered"
#define TAG "FlameSensorListener"
static bool is(const char*k,const char*v){
 char b[96]={0};return __system_property_get(k,b)>0&&!strcmp(b,v);
}
static bool allowed(void){
 return getuid()==1000&&geteuid()==1000&&getgid()==1000&&getegid()==1000&&
 is("ro.product.vendor.device","flame")&&is("ro.boot.flame_sensor_registry","1")&&
 is(BASE "registry_ready","1")&&is(BASE "ssc_ready","1")&&is(BASE "first_hal_released","0");
}
static bool ack;
static void mark(const char*s,int rc,int e){
 char buf[92];snprintf(buf,sizeof buf,"%s/%d/%d",s,rc,e);
 int p=__system_property_set(BASE "rpc_stage",buf);
 __android_log_print(rc?6:4,TAG,"R5 stage/rc/errno=%s property=%d",buf,p);
}
static int fail(const char*s,int rc){
 int e=*__errno();if(ack)__system_property_set(ACK,"0");mark(s,rc,e);__system_property_set(BASE "rpc_failed","1");return 1;
}
#define STEP(label,call) do {mark(label,0,0);*__errno()=0;int r=(call);if(r)return fail(label,r);}while(0)
int main(int argc,char**argv){
 if(argc!=2||strcmp(argv[1],"sensorspd")||!allowed()||is(ACK,"1"))return fail("guard",-1);
 unsigned long set=1UL<<13;
 if(signal(14,0)==(void*)-1||sigprocmask(1,&set,0))return fail("timer",-1);
 alarm(27);
 STEP("registry",flame_registry_ready());
 unsigned pd=~0u,h=~0u,ev=~0u;
 STEP("static_pd",remote_handle_open(PREFIX "createstaticpd:sensorspd",&pd));
 STEP("listener_open",remote_handle_open("adsp_default_listener",&h));
 if(h==~0u)return fail("handle",-1);
 STEP("register",remote_handle_invoke(h,0,0));
 STEP("eventfd",remote_handle_open(PREFIX "geteventfd",&ev));
 if(ev>2147483647||fcntl(ev,1)<0)return fail("fd",-1);
 char path[64],target[64];
 snprintf(path,sizeof path,"/proc/self/fd/%u",ev);
 long n=readlink(path,target,63);
 if(n<1||n>=63)return fail("readlink",-1);
 target[n]=0;if(strcmp(target,"anon_inode:[eventfd]"))return fail("fd_kind",-1);
 if(!allowed())return fail("window_closed",-1);
 STEP("publish",__system_property_set(ACK,"1"));
 ack=true;alarm(0);mark("registered",0,0);
 struct pfd p={(int)ev,1,0};bool seen=false;
 /* Snapshot from the main loop, never from the DSP callback. After a bounded
    startup window return to the original eventfd sleep on a proven reverse. */
 unsigned period=0,limit=600;char previous[92]={0};
 for(;;){
  int r=poll(&p,1,period>=limit?(seen?-1:2000):250);
  if(r==0 && period<limit && (++period==1 || period%8==0)){
   uint32_t v[9];char buf[92];flame_io_snapshot(v);
   snprintf(buf,sizeof buf,"%x/%x/%x/%x/%x/%x/%x/%x/%x",v[0],v[1],v[2],v[3],v[4],v[5],v[6],v[7],v[8]);
   if(strcmp(previous,buf)){snprintf(previous,sizeof previous,"%s",buf);
    __system_property_set(BASE "rpc_io",buf);}
  }
  if(r<0){if(*__errno()==4)continue;return fail("poll",r);}
  if(!seen&&flame_reverse_count()){seen=true;mark("reverse",0,0);}
  if(!r)continue;
  if(p.revents!=1)return fail("revents",p.revents);
  uint64_t v=0;if(eventfd_read(ev,&v)||v)return fail("exit_event",-1);
 }
}
