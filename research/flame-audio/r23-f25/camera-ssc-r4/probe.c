#include <android/sensor.h>
#include <android/looper.h>
#include <stdio.h>
#include <time.h>
#include <stdint.h>
static int64_t now(void){
 struct timespec t;
 if(clock_gettime(CLOCK_MONOTONIC,&t))return -1;
 return (int64_t)t.tv_sec*1000+t.tv_nsec/1000000;
}
int main(void){
 ASensorManager *m=ASensorManager_getInstanceForPackage("com.android.shell");
 ALooper *l=ALooper_prepare(ALOOPER_PREPARE_ALLOW_NON_CALLBACKS);
 if(!m||!l)return 2;
 ASensorEventQueue *q=ASensorManager_createEventQueue(m,l,1,NULL,NULL);
 if(!q)return 3;
 const int type[]={ASENSOR_TYPE_ACCELEROMETER,ASENSOR_TYPE_GYROSCOPE};
 const ASensor *s[2]; int active[2]={0},count[2]={0}; int64_t last[2]={0};
 for(int i=0;i<2;i++){
  s[i]=ASensorManager_getDefaultSensor(m,type[i]);
  int e=s[i]?ASensorEventQueue_enableSensor(q,s[i]):-1;
  active[i]=s[i]&&e==0;
  int r=active[i]?ASensorEventQueue_setEventRate(q,s[i],50000):-1;
  printf("type=%d present=%d enable=%d rate=%d\n",type[i],!!s[i],e,r);
 }
 int64_t start=now();
 for(int pass=0;pass<300 && start>=0 && now()-start<4000 && (active[0]||active[1]);pass++){
  int result=ALooper_pollOnce(100,NULL,NULL,NULL);
  if(result==ALOOPER_POLL_ERROR)break;
  ASensorEvent events[32];
  ssize_t n=ASensorEventQueue_getEvents(q,events,32);
  for(int j=0;j<n;j++)for(int i=0;i<2;i++){
   if(active[i]&&events[j].type==type[i]&&events[j].timestamp>last[i]){
    last[i]=events[j].timestamp;count[i]++;
   }
  }
 }
 for(int i=0;i<2;i++)if(active[i])ASensorEventQueue_disableSensor(q,s[i]);
 ASensorManager_destroyEventQueue(m,q);
 printf("actual events accel=%d gyro=%d\n",count[0],count[1]);
 return count[0]>=2&&count[1]>=2?0:4;
}
