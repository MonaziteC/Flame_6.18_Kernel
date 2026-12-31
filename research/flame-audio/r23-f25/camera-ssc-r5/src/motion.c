// Android NDK sensor ABI, arm64. No camera API, no network or storage.
#include <stdint.h>
#include <stddef.h>
typedef struct {int32_t version,sensor,type,reserved; int64_t ts; float data[16];uint32_t flags,pad[3];} Event;
_Static_assert(sizeof(Event)==104,"ASensorEvent arm64");
extern void *ALooper_prepare(int),*ASensorManager_getInstanceForPackage(const char*),*ASensorManager_createEventQueue(void*,void*,int,void*,void*),*ASensorManager_getDefaultSensor(void*,int);
extern int ALooper_pollOnce(int,int*,int*,void**),ASensorEventQueue_enableSensor(void*,void*),ASensorEventQueue_disableSensor(void*,void*),ASensorEventQueue_setEventRate(void*,void*,int),ASensorManager_destroyEventQueue(void*,void*),ASensor_getMinDelay(void*);
extern long ASensorEventQueue_getEvents(void*,Event*,size_t);
extern int printf(const char*,...),clock_gettime(int,long*);
static long ms(void){long t[2];return clock_gettime(1,t)?-1:t[0]*1000+t[1]/1000000;}
struct sample {void *s;int active,count,back,bad,change;long first,last,gap;float prev[4];};
static const int ids[]={1,4,2,5,8,6,9,10,11,15,20,14,16,35};
int main(void){
 void *l=ALooper_prepare(1),*m=ASensorManager_getInstanceForPackage("com.android.shell");
 if(!l||!m)return 2;
 void *q=ASensorManager_createEventQueue(m,l,1,0,0);if(!q)return 3;
 int ok=1;
 for(int pass=0;pass<2;pass++){
  struct sample a[36]={0};
  for(unsigned i=0;i<sizeof(ids)/sizeof(*ids);i++){
   int k=ids[i];void*s=a[k].s=ASensorManager_getDefaultSensor(m,k);
   int e=s?ASensorEventQueue_enableSensor(q,s):-1,r=-1;
   if(!e){a[k].active=1;int d=ASensor_getMinDelay(s);if(d>0)r=ASensorEventQueue_setEventRate(q,s,d>40000?d:40000);}
   printf("pass=%d type=%d present=%d enable=%d rate=%d\n",pass+1,k,!!s,e,r);
  }
  long start=ms(),now; if(start<0)return 5;
  while((now=ms())>=start&&now-start<(pass?3000:6000)){
   int rc=ALooper_pollOnce(100,0,0,0);if(rc==-4)return 6;
   Event ev[32];long n=ASensorEventQueue_getEvents(q,ev,32);
   for(long i=0;i<n;i++){
    Event *v=&ev[i];int k=v->type;if(k<=0||k>=36||!a[k].active)continue;
    struct sample*t=&a[k];int dims=(k==5||k==6||k==8)?1:(k==11||k==15||k==20?4:3),diff=0;
    if(v->ts<=0||v->version!=104){t->bad++;continue;}
    for(int j=0;j<dims;j++){float x=v->data[j];if(!__builtin_isfinite(x))t->bad++;if(t->count&&x!=t->prev[j])diff=1;t->prev[j]=x;}
    if(!t->count)t->first=v->ts;else{long dt=v->ts-t->last;if(dt<=0)t->back++;if(dt>t->gap)t->gap=dt;}
    t->change+=diff;t->last=v->ts;t->count++;
   }
  }
  for(int k=1;k<36;k++)if(a[k].active){
   struct sample*t=&a[k];int rc=ASensorEventQueue_disableSensor(q,t->s);
   printf("pass=%d type=%d events=%d changes=%d invalid=%d nonmonotonic=%d span_ms=%ld max_gap_ms=%ld disable=%d\n",pass+1,k,t->count,t->change,t->bad,t->back,(t->last-t->first)/1000000,t->gap/1000000,rc);
  }
  for(int k=1;k<=4;k+=3)if(a[k].count<10||!a[k].change||a[k].bad||a[k].back)ok=0;
 }
 ASensorManager_destroyEventQueue(m,q);printf("motion_core_both_passes=%d (see individual sensors above)\n",ok);return ok?0:4;
}
