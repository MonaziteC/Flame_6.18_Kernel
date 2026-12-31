#include "flame_raw16_unpack.h"
#include <vector>
#include <cassert>
#include <cstdio>
#include <cstdint>
#include <chrono>
using flame_raw::unpack10;
int main(){
 const size_t w=4032,h=3024,is=5120,os=8192;
 std::vector<uint8_t> src(is*h,0xa5), out(os*h,0xcc), copy(os*h,0xee);
 unsigned cls=0;uint64_t n=0;
 for(size_t y=0;y<h;y++)for(size_t x=0;x<w;x+=4){
  auto p=src.data()+y*is+x/4*5;
  p[4]=0;
  for(unsigned i=0;i<4;i++){unsigned v=(x+i+17*y)&1023;p[i]=v>>2;p[4]|=(v&3)<<(2*i);}
 }
 auto t=std::chrono::steady_clock::now();
 assert(unpack10(src.data(),src.size(),is,out.data(),out.size(),os,w,h));
 double ms=std::chrono::duration<double,std::milli>(std::chrono::steady_clock::now()-t).count();
 for(size_t y=0;y<h;y++)for(size_t x=0;x<w;x++){auto o=out.data()+y*os+2*x;unsigned v=o[0]|(o[1]<<8);assert(v==((x+17*y)&1023));cls|=1u<<(v&3);n++;}
 assert(cls==15);
 for(size_t y=0;y<h;y++)for(size_t x=w*2;x<os;x++)assert(out[y*os+x]==0xcc);
 assert(flame_raw::copy16(out.data(),out.size(),os,copy.data(),copy.size(),os,w,h));
 for(size_t y=0;y<h;y++)for(size_t x=0;x<w*2;x++)assert(copy[y*os+x]==out[y*os+x]);
 auto old=out;
 assert(!unpack10(src.data(),(h-1)*is+w/4*5-1,is,out.data(),out.size(),os,w,h));
 assert(!unpack10(src.data(),src.size(),is,out.data(),(h-1)*os+2*w-1,os,w,h));
 assert(!unpack10(src.data(),src.size(),w/4*5-1,out.data(),out.size(),os,w,h));
 assert(!unpack10(src.data(),src.size(),is,out.data(),out.size(),w*2-1,w,h));
 assert(!unpack10(src.data(),src.size(),is,src.data(),src.size(),os,w,h));
 assert(!unpack10(src.data(),src.size(),is,out.data(),out.size(),os,w-1,h));
 assert(!unpack10(src.data(),src.size(),is,out.data(),out.size(),os,SIZE_MAX/2,h));
 assert(out==old);
 printf("RAW10->RAW16 all %llu pixels exact, all 4 low bits, row padding preserved; short/stride/overflow/alias rejected; host %.2f ms\n",(unsigned long long)n,ms);
}
