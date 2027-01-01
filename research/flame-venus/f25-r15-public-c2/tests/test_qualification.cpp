#include <v4l2_codec2/common/FlameQualificationAu.h>
#include "PublicRuntimeState.h"
#include <cassert>
#include <fstream>
#include <iterator>
#include <thread>
#include <vector>
#include <iostream>
using namespace android::flame_venus;
using flame::public_c2::RuntimeState;
int main(int argc,char**argv){
 assert(argc==2);std::ifstream f(argv[1],std::ios::binary);assert(f);std::vector<uint8_t>b(std::istreambuf_iterator<char>(f),{});
 assert(b.size()==16389);std::vector<size_t> starts;
 for(size_t off=0;off<b.size();){size_t h=startCode(b.data(),b.size(),off);assert(h);if((b[off+h]&31)==9)starts.push_back(off);off=nextNal(b.data(),b.size(),off+h+1);}
 starts.push_back(b.size());assert(starts.size()==25);
 for(size_t i=0;i<24;i++)assert(qualifiedAccessUnit(b.data()+starts[i],starts[i+1]-starts[i],i==0));
 auto bad=b;bad[10]^=1;assert(!qualifiedAccessUnit(bad.data(),starts[1],true));
 assert(!qualifiedAccessUnit(b.data(),starts[1]+1,true));
 assert(!qualifiedAccessUnit(b.data()+starts[1],starts[2]-starts[1],true));
 auto wrong=b;for(size_t off=starts[1];off<starts[2];){auto h=startCode(wrong.data(),wrong.size(),off);if((wrong[off+h]&31)==1){wrong[off+h]|=0x80;break;}off=nextNal(wrong.data(),wrong.size(),off+h+1);}assert(!qualifiedAccessUnit(wrong.data()+starts[1],starts[2]-starts[1],false));
 for(size_t len=0;len<starts[1];len+=13)(void)qualifiedAccessUnit(b.data(),len,true);
 RuntimeState s;assert(!s.canCreate()&&!s.canProbe()&&s.beginProbe()&&!s.canCreate()&&s.canProbe()&&s.ready()&&s.canCreate());s.fail();assert(!s.canProbe()&&!s.canCreate()&&!s.beginProbe()&&!s.ready());
 for(int i=0;i<1000;i++){RuntimeState q;assert(q.beginProbe());std::thread t([&]{q.fail();});std::thread u([&]{q.ready();});t.join();u.join();assert(!q.canCreate()&&!q.canProbe());}
 std::cout<<"Actual generated 24-AU fixture and invalid/oversize/non-IDR cases PASS; state 1000 fail/ready races terminal. Host only.\n";
}
