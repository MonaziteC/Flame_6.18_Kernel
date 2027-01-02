#include "../copy_nv12.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>
static uint8_t y[1100000],c[1100000],d[1600000],ref[1600000];
using namespace android::flame_encoder;
int main(){
 unsigned count=0;
 unsigned widths[]={2,14,16,18,34,62,128,318,640,1280},heights[]={2,18,32,126,480,720},gaps[]={0,7,32};
 for(unsigned w:widths)
 for(unsigned h:heights)
 for(unsigned gap:gaps)for(int mode=0;mode<4;mode++){
  unsigned step=mode<2?1:2,ys=w+gap,us=w/2*step+gap,vs=us+(step==1?gap:0);
  unsigned s=(w+127)&~127,t=(h+31)&~31,uv=s*t;
  unsigned len=uv*3/2+17;memset(d,50,len);memset(ref,0,len);
  auto u=&c[0],v=u+(step==2?1:us*h/2);
  if(mode&1){if(step==1)v=u+vs*h/2;auto tmp=u;u=v;v=tmp;}
  for(unsigned i=0;i<uv/2;i++)ref[uv+i]=128;
  for(unsigned r=0;r<h;r++)for(unsigned x=0;x<w;x++){
   ref[r*s+x]=y[r*ys+x]=uint8_t(x+r*7);
   if(r<h/2&&x<w/2){
    ref[uv+r*s+2*x]=u[r*us+x*step]=uint8_t(123+x*5+r);
    ref[uv+r*s+2*x+1]=v[r*vs+x*step]=uint8_t(99+x+r*5);
   }
  }
  assert(pack420(d,len,s,t,w,h,y,u,v,ys,us,vs,step)&&!memcmp(d,ref,len));
  assert(!pack420(d,uv*3/2-1,s,t,w,h,y,u,v,ys,us,vs,step));
  ++count;
 }
 printf("%u comparisons plus undersized rejects\n",count);return 0;
}
