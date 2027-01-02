#include "../copy_nv12.h"
#include <vector>
#include <cassert>
#include <cstdio>
using namespace android::flame_encoder;
int main(){
 unsigned count=0;
 for(unsigned w:{2,14,16,18,34,62,128,318,640,1280})
 for(unsigned h:{2,18,32,126,480,720})
 for(unsigned gap:{0,7,32})for(int mode:{0,1,2,3}){
  unsigned step=mode<2?1:2,ys=w+gap,us=w/2*step+gap,vs=us+(step==1?gap:0);
  unsigned s=(w+127)&~127,t=(h+31)&~31,uv=s*t;
  std::vector<uint8_t> y(ys*h),c((us+vs)*h/2),d(uv*3/2+17,50),ref(d.size());
  auto u=c.data(),v=u+(step==2?1:us*h/2);
  if(mode&1){if(step==1)v=u+vs*h/2;auto tmp=u;u=v;v=tmp;}
  for(unsigned i=0;i<uv/2;i++)ref[uv+i]=128;
  for(unsigned r=0;r<h;r++)for(unsigned x=0;x<w;x++){
   ref[r*s+x]=y[r*ys+x]=uint8_t(x+r*7);
   if(r<h/2&&x<w/2){
    ref[uv+r*s+2*x]=u[r*us+x*step]=uint8_t(123+x*5+r);
    ref[uv+r*s+2*x+1]=v[r*vs+x*step]=uint8_t(99+x+r*5);
   }
  }
  assert(pack420(d.data(),d.size(),s,t,w,h,y.data(),u,v,ys,us,vs,step)&&d==ref);
  assert(!pack420(d.data(),uv*3/2-1,s,t,w,h,y.data(),u,v,ys,us,vs,step));
  ++count;
 }
 printf("%u comparisons plus undersized rejects\n",count);
}
