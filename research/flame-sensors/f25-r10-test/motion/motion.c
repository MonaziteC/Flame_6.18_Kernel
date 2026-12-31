// SPDX-License-Identifier: Apache-2.0
// Public NDK only. No properties, sockets, files, permissions, synthetic sensors, or writes.
#include <android/looper.h>
#include <android/sensor.h>
#include <errno.h>
#include <inttypes.h>
#include <stdio.h>
#include <string.h>
#include <time.h>
#include <unistd.h>
#include "sample.h"
#include "queue_window.h"
struct spec {int type,dims;const char*family;int handle;};
static const struct spec tests[]={{1,3,"physical",0xb},{4,3,"physical",0x29},{2,3,"physical",0x15},{5,1,"physical",0x33},{8,1,"physical",0x52},{6,1,"physical",0x3d},{14,6,"uncal",0x8d},{16,6,"uncal",0xa1},{35,6,"uncal",0x15f},{9,3,"fusion",0x8007},{10,3,"fusion",0x8008},{11,4,"fusion",0x800a},{15,4,"fusion",0x8005},{20,4,"fusion",0x8006}};
enum{ N=sizeof(tests)/sizeof(tests[0]) };
static int64_t ns(clockid_t c){struct timespec t={0};return clock_gettime(c,&t)?-1:(int64_t)t.tv_sec*1000000000+t.tv_nsec;}
static const char *str(const char *s){return s?s:"(null)";}
// Fail early at build time if the public NDK constants ever differ.
_Static_assert((int)FW_POLL_ERROR==(int)ALOOPER_POLL_ERROR &&
 (int)FW_INPUT==(int)ALOOPER_EVENT_INPUT && (int)FW_ERROR==(int)ALOOPER_EVENT_ERROR &&
 (int)FW_HANGUP==(int)ALOOPER_EVENT_HANGUP && (int)FW_INVALID==(int)ALOOPER_EVENT_INVALID,
 "NDK looper ABI");
struct queue_ctx { ASensorEventQueue *q; struct stream *s; int ident; int extra; };
static int64_t monotonic(void *unused){(void)unused;return ns(CLOCK_MONOTONIC);}
static int poll_queue(void *ptr,int ms){
 const struct queue_ctx *c=ptr;int events=0;
 int id=ALooper_pollOnce(ms,NULL,&events,NULL);
 int rc=fw_poll_state(id,events,c->ident);
 if(rc<0)printf("poll_error=%d events=%#x\n",id,events);
 return rc;
}
static long drain_queue(void *ptr){
 struct queue_ctx *c=ptr;
 ASensorEvent ev[FW_EVENTS];
 ssize_t n=ASensorEventQueue_getEvents(c->q,ev,FW_EVENTS);
 if(n<=0||n>FW_EVENTS)return n;
 int64_t boot=ns(CLOCK_BOOTTIME);if(boot<=0)return -EIO;
 for(ssize_t i=0;i<n;i++){
  if(ev[i].type==ASENSOR_TYPE_ADDITIONAL_INFO){c->extra++;continue;}
  for(int j=0;j<N;j++)if(c->s[j].registered&&ev[i].type==c->s[j].type){
   observe(&c->s[j],ev[i].sensor,ev[i].type,ev[i].version,sizeof(ev[i]),ev[i].timestamp,boot,ev[i].data);break;
  }
 }
 return n;
}
static const struct window_ops window_ops={monotonic,poll_queue,drain_queue};
int main(void){
 setvbuf(stdout,NULL,_IOLBF,0); alarm(45);
 uid_t uid=getuid();
 if(uid!=0&&uid!=2000){puts("transport_error=unexpected_uid");return 2;}
 printf("probe_uid=%u attribution=%s\n",(unsigned)uid,uid==2000?"com.android.shell":"native_uid_package_lookup");
 // AOSP SensorManager public API resolves an empty package from the actual UID.
 // No attribution spoof, no root transition or permission change. Existing root
 // may legitimately be denied; that is unproven, never fake data.
 ALooper *lo=ALooper_prepare(ALOOPER_PREPARE_ALLOW_NON_CALLBACKS);ASensorManager *m=ASensorManager_getInstanceForPackage(uid==2000?"com.android.shell":"");
 if(!lo||!m){puts("transport_error=no_manager_or_looper");return 2;}
 ASensorList ls=NULL;int cnt=ASensorManager_getSensorList(m,&ls);printf("inventory=%d\n",cnt);
 if(cnt<0||cnt>2048||(cnt&&!ls))return 2;
 for(int n=0;n<cnt;n++)printf("inventory type=%d handle=%#x wake=%d mode=%d min_us=%d string=%s name=%s vendor=%s\n",
  ASensor_getType(ls[n]),(unsigned)ASensor_getHandle(ls[n]),ASensor_isWakeUpSensor(ls[n]),ASensor_getReportingMode(ls[n]),ASensor_getMinDelay(ls[n]),str(ASensor_getStringType(ls[n])),str(ASensor_getName(ls[n])),str(ASensor_getVendor(ls[n])));
 int physical=1,core=1,uncal=1,fusion=1;
 for(int p=1;p<=2;p++){
  // Fresh queue prevents buffered events from the first activation satisfying the second.
  int ident=5+p;
  ASensorEventQueue *q=ASensorManager_createEventQueue(m,lo,ident,NULL,NULL);if(!q){puts("transport_error=queue_creation");return 2;}
  struct stream s[N]={0};const ASensor *ss[N]={0};
  int extra_rc=ASensorEventQueue_requestAdditionalInfoEvents(q,true);
  printf("window=%d additional_info_subscription_rc=%d (ignored in measured sample counts)\n",p,extra_rc);
  printf("window=%d rotate_slowly_cover_uncover_front_twice_in_10s\n",p);
  for(int j=0;j<N;j++){
   const struct spec *t=tests+j;struct stream *k=s+j;k->type=t->type;k->dims=t->dims;
   ss[j]=ASensorManager_getDefaultSensor(m,t->type);if(!ss[j])continue;k->present=1;
   k->handle=ASensor_getHandle(ss[j]);
   if(k->handle!=t->handle){printf("unexpected_default_handle type=%d observed=%#x expected=%#x\n",t->type,(unsigned)k->handle,(unsigned)t->handle);continue;}
   int delay=ASensor_getMinDelay(ss[j]);int us=delay>40000?delay:40000;
   k->start=ns(CLOCK_BOOTTIME);if(k->start<=0){puts("transport_error=boottime");return 2;}
   int e=ASensorEventQueue_registerSensor(q,ss[j],us,0);k->registered=(e==0);
   printf("register window=%d family=%s type=%d handle=%#x period_us=%d rc=%d\n",p,t->family,t->type,(unsigned)k->handle,us,e);
  }
  struct queue_ctx ctx={q,s,ident,0};
  struct window_stats stats={0};
  int rc=fw_window(&window_ops,&ctx,10000,&stats);
  int ioerror=rc!=WIN_COMPLETE||stats.elapsed_ms<10000;
  printf("window_status window=%d complete=%d elapsed_ms=%"PRId64" poll_calls=%d idle=%d readable=%d batches=%d empty=%d interrupted=%d read_error=%ld result=%d additional_info_ignored=%d\n",
   p,!ioerror,stats.elapsed_ms,stats.waits,stats.idle,stats.drains,stats.reads,stats.empties,stats.interrupted,stats.read_error,rc,ctx.extra);
  for(int j=0;j<N;j++){
   int d=0;if(s[j].registered)d=ASensorEventQueue_disableSensor(q,ss[j]);s[j].ioerror=ioerror||(d!=0);
   const struct stream *k=s+j;int r=result(k);
   printf("sample window=%d family=%s type=%d handle=%#x status=%s events=%d changes=%d stale=%d invalid=%d out_of_order=%d wrong_handle=%d span_ms=%"PRId64" max_gap_ms=%"PRId64" disable_rc=%d",p,tests[j].family,k->type,(unsigned)k->handle,result_words[r],k->n,k->changes,k->stale,k->invalid,k->badorder,k->foreign,(int64_t)((k->last-k->first)/1000000),(int64_t)(k->gap/1000000),d);
   if(k->type==8&&k->n){printf(" near=%d far=%d",k->lo[0]<=0.5f,k->hi[0]>=4.0f);}
   if(k->type==5)printf(" rises=%d falls=%d",k->rises,k->falls);
   if(k->n){printf(" range=");for(int i=0;i<k->dims;i++)printf("%s%.6g..%.6g",i?",":"",(double)k->lo[i],(double)k->hi[i]);}puts("");
   if(r!=VERIFIED){if(j<2)core=0;if(j<6)physical=0;else if(j<9)uncal=0;else fusion=0;}
  }
  if(ASensorManager_destroyEventQueue(m,q)!=0){puts("transport_error=destroy_queue");return 2;}
 }
 printf("motion_core_both_passes=%d physical6_both_passes=%d uncal3_both_passes=%d fusion5_both_passes=%d\n",core,physical,uncal,fusion);
 puts("Scope: six public default physical types and listed diagnostic streams. No claim for screen-off wakeup, gestures, squeeze, radar or all other Android sensors.");
 return physical&&uncal&&fusion?0:4;
}
