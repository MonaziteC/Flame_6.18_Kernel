#include "Finish.h"
using android::flame_encoder::Finish;
int main(){
 unsigned accepted=0;
 for(unsigned n=0;n<64;n++){
  if(Finish::admit(n&1,n&2,n&4,n&8,n&16,n&32)){
   if(n!=17&&n!=33&&n!=49)return 1;
   ++accepted;
  }
 }
 if(accepted!=3)return 2;
 for(unsigned count=1;count<=32;count++)for(unsigned slots=1;slots<=8;slots++)
 for(unsigned start=0;start<=count&&start<=slots;start++){
  unsigned pending=count-start,active=start,done=0,ends=0;
  for(unsigned tick=0;tick<100&&done<count;tick++){
   while(pending&&active<slots){--pending;++active;}
   bool last=Finish::reserve(true,pending,active);
   bool clean=last&&tick%3==2;
   while(active&&Finish::release(true,true,last&&active==1,clean)){
    --active;++done;
    if(!active&&last){++ends;if(done!=count||!clean)return 3;}
   }
   if(!pending&&!clean&&!active)return 4;
  }
  if(done!=count||ends!=1)return 5;
 }
 for(unsigned x=0;x<16;x++){
  if(Finish::release(x&1,x&2,x&4,x&8)!=(x==3||x==11||x==15))return 6;
 }
 return 0;
}
