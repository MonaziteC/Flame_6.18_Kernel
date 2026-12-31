#include "Sha256.h"
#include <cstdio>
#include <cassert>
#include <cstring>
using flame::public_c2::Sha256;
int main(){
 Sha256 h;uint8_t b[137],out[32];size_t n;
 while((n=std::fread(b,1,sizeof b,stdin)))h.update(b,n);
 assert(!std::ferror(stdin));h.finish(out);
 for(auto x:out)std::printf("%02x",x);
 std::puts("");
}
