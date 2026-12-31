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
struct spec {int type,dims;const char*family;};
static const struct spec tests[]={{1,3,"physical"},{4,3,"physical"},{2,3,"physical"},{5,1,"physical"},{8,1,"physical"},{6,1,"physical"},{14,6,"uncal"},{16,6,"uncal"},{35,6,"uncal"},{9,3,"fusion"},{10,3,"fusion"},{11,4,"fusion"},{15,4,"fusion"},{20,4,"fusion"}};
enum{ N=sizeof(tests)/sizeof(tests[0]) };
static int64_t ns(clockid_t c){struct timespec t={0};return clock_gettime(c,&t)?-1:(int64_t)t.tv_sec*1000000000+t.tv_nsec;}
static const char *str(const char *s){return s?s:"(null)";}
int main(void){
 setvbuf(stdout,NULL,_IOLBF,0); alarm(30);
 ALooper *lo=ALooper_prepare(ALOOPER_PREPARE_ALLOW_NON_CALLBACKS);ASensorManager *m=ASensorManager_getInstanceForPackage("com.android.shell");
 if(!lo||!m){puts("transport_error=no_manager_or_looper");return 2;}
 ASensorList ls=NULL;int cnt=ASensorManager_getSensorList(m,&ls);printf("inventory=%d\n",cnt);
 if(cnt<0||cnt>2048||(cnt&&!ls))return 2;
 for(int n=0;n<cnt;n++)printf("inventory type=%d handle=%#x wake=%d mode=%d min_us=%d string=%s name=%s vendor=%s\n",
  ASensor_getType(ls[n]),(unsigned)ASensor_getHandle(ls[n]),ASensor_isWakeUpSensor(ls[n]),ASensor_getReportingMode(ls[n]),ASensor_getMinDelay(ls[n]),str(ASensor_getStringType(ls[n])),str(ASensor_getName(ls[n])),str(ASensor_getVendor(ls[n])));
 int physical=1,core=1;
 for(int p=1;p<=2;p++){
  // Fresh queue prevents buffered events from the first activation satisfying the second.
  ASensorEventQueue *q=ASensorManager_createEventQueue(m,lo,5,NULL,NULL);if(!q){puts("transport_error=queue_creation");return 2;}
  struct stream s[N]={0};const ASensor *ss[N]={0};
  printf("window=%d rotate_slowly_cover_uncover_front_twice\n",p);
  for(int j=0;j<N;j++){
   const struct spec *t=tests+j;struct stream *k=s+j;k->type=t->type;k->dims=t->dims;
   ss[j]=ASensorManager_getDefaultSensor(m,t->type);if(!ss[j])continue;k->present=1;
   k->handle=ASensor_getHandle(ss[j]);int delay=ASensor_getMinDelay(ss[j]);int us=delay>40000?delay:40000;
   k->start=ns(CLOCK_BOOTTIME);if(k->start<=0){puts("transport_error=boottime");return 2;}
   int e=ASensorEventQueue_registerSensor(q,ss[j],us,0);k->registered=(e==0);
   printf("register window=%d family=%s type=%d handle=%#x period_us=%d rc=%d\n",p,t->family,t->type,(unsigned)k->handle,us,e);
  }
  int64_t end=ns(CLOCK_MONOTONIC);if(end<=0)return 2;end+=5000000000LL;
  int ioerror=0;int64_t now;
  while((now=ns(CLOCK_MONOTONIC))>0&&now<end){
   int id=ALooper_pollOnce(100,NULL,NULL,NULL);
   if(id==ALOOPER_POLL_ERROR){printf("poll_error=%d\n",id);ioerror=1;break;}
   for(int batch=0;batch<16;batch++){
    int h=ASensorEventQueue_hasEvents(q);if(h<0){printf("queue_error=%d\n",h);ioerror=1;break;}if(!h)break;
    ASensorEvent ev[64];ssize_t n=ASensorEventQueue_getEvents(q,ev,64);if(n==-EAGAIN||n==-EWOULDBLOCK||n==0)break;
    if(n<0||n>64){printf("read_error=%zd\n",n);ioerror=1;break;}int64_t boot=ns(CLOCK_BOOTTIME);
    for(ssize_t i=0;i<n;i++)for(int j=0;j<N;j++)if(s[j].registered&&ev[i].type==s[j].type){
     observe(&s[j],ev[i].sensor,ev[i].type,ev[i].version,sizeof(ev[i]),ev[i].timestamp,boot,ev[i].data);break;}
   }
   if(ioerror)break;
  }
  if(now<=0)ioerror=1;
  for(int j=0;j<N;j++){
   int d=0;if(s[j].registered)d=ASensorEventQueue_disableSensor(q,ss[j]);s[j].ioerror=ioerror||(d!=0);
   const struct stream *k=s+j;int r=result(k);
   printf("sample window=%d family=%s type=%d handle=%#x status=%s events=%d changes=%d stale=%d invalid=%d out_of_order=%d wrong_handle=%d span_ms=%"PRId64" max_gap_ms=%"PRId64" disable_rc=%d",p,tests[j].family,k->type,(unsigned)k->handle,result_words[r],k->n,k->changes,k->stale,k->invalid,k->badorder,k->foreign,(int64_t)((k->last-k->first)/1000000),(int64_t)(k->gap/1000000),d);
   if(k->n){printf(" range=");for(int i=0;i<k->dims;i++)printf("%s%.6g..%.6g",i?",":"",(double)k->lo[i],(double)k->hi[i]);}puts("");
   if(r!=VERIFIED){if(j<2)core=0;if(j<6)physical=0;}
  }
  if(ASensorManager_destroyEventQueue(m,q)!=0){puts("transport_error=destroy_queue");return 2;}
 }
 printf("motion_core_both_passes=%d physical6_both_passes=%d\n",core,physical);
 puts("Scope: six public default physical types and listed diagnostic streams. No claim for wakeup, gestures, squeeze, radar or all other Android sensors.");
 return physical?0:4;
}
