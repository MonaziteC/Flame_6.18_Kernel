// SPDX-License-Identifier: BSD-3-Clause
#pragma once
#include <stddef.h>
#include <stdint.h>
// Called only after C2 component order, root offsets and Mapper bounds are checked.
// No overread at the end of an active row, including the last interleaved sample.
namespace android::flame_encoder {
inline bool pack420(uint8_t *dst,size_t len,unsigned stride,unsigned scan,
                    unsigned w,unsigned h,const uint8_t* y,const uint8_t* u,const uint8_t* v,
                    unsigned ys,unsigned us,unsigned vs,unsigned step) {
 if (!dst||!y||!u||!v||!w||!h||((w|h)&1)||w>stride||h>scan||
     (step!=1&&step!=2)||ys<w||us<(w/2-1)*step+1||vs<(w/2-1)*step+1||
     len>8*1024*1024||uint64_t(stride)*scan>len)return false;
 const size_t uv=size_t(stride)*scan, rows=((h/2+15)/16)*16;
 if(rows>(len-uv)/stride)return false;
 if(step==2 && (us!=vs || (uintptr_t(u)>uintptr_t(v)?uintptr_t(u)-uintptr_t(v):uintptr_t(v)-uintptr_t(u))!=1))return false;
 for(unsigned r=0;r<h;r++){
  auto out=dst+size_t(r)*stride;
  __builtin_memcpy(out,y+size_t(r)*ys,w);
  __builtin_memset(out+w,0,stride-w);
 }
 __builtin_memset(dst+size_t(h)*stride,0,uv-size_t(h)*stride);
 for(unsigned r=0;r<h/2;r++){
  auto out=dst+uv+size_t(r)*stride;
  auto cb=u+size_t(r)*us,cr=v+size_t(r)*vs;
  if(step==2 && uintptr_t(cb)<uintptr_t(cr))__builtin_memcpy(out,cb,w);
  else {
   unsigned i=0;
#if defined(__aarch64__) || defined(FLAME_TEST_SHUFFLE)
   typedef uint8_t bytes16 __attribute__((vector_size(16)));
   for(;i+16<=w;i+=16){
    bytes16 a;
    if(step==2){
     __builtin_memcpy(&a,cr+i,16);
     a=__builtin_shufflevector(a,a,1,0,3,2,5,4,7,6,9,8,11,10,13,12,15,14);
    }else{
     typedef uint8_t bytes8 __attribute__((vector_size(8)));
     bytes8 b,c;
     __builtin_memcpy(&b,cb+i/2,8);__builtin_memcpy(&c,cr+i/2,8);
     a=__builtin_shufflevector(b,c,0,8,1,9,2,10,3,11,4,12,5,13,6,14,7,15);
    }
    __builtin_memcpy(out+i,&a,16);
   }
#endif
   for(;i<w;i+=2){out[i]=cb[(i/2)*step];out[i+1]=cr[(i/2)*step];}
  }
  __builtin_memset(out+w,128,stride-w);
 }
 const size_t end=uv+rows*stride;
 __builtin_memset(dst+uv+size_t(h/2)*stride,128,(rows-h/2)*stride);
 __builtin_memset(dst+end,0,len-end);
 return true;
}
}
