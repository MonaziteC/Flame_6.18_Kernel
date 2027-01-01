// SPDX-License-Identifier: LGPL-2.1-or-later
// Synthetic byte buffers only. No camera, hardware, files, or user data.
#include "flame_bgr_nv12.h"
#include <cstddef>
#include <cstdint>
using flame_camera::Bt601Range;
using flame_camera::bgr24ToNv12;
extern "C" bool old_bgr24(const uint8_t*, size_t, size_t, uint8_t*, size_t,
                            size_t, uint8_t*, size_t, size_t, size_t, size_t, Bt601Range);
constexpr unsigned kCapacity=100000;
alignas(64) static uint8_t src[kCapacity], y[kCapacity], u[kCapacity], yo[kCapacity], uo[kCapacity];
static uint32_t state=0x41ce72a1u;
static uint32_t rnd(){state^=state<<13;state^=state>>17;state^=state<<5;return state;}
static void fill(uint8_t* p,unsigned n,uint8_t v){for(unsigned i=0;i<n;++i)p[i]=v;}
static bool eq(const uint8_t*a,const uint8_t*b,unsigned n){for(unsigned i=0;i<n;++i)if(a[i]!=b[i])return false;return true;}
static bool run(unsigned w,unsigned h,unsigned si,unsigned yi,unsigned ui,unsigned dx,unsigned dy,unsigned du, Bt601Range range){
    unsigned sb=si*(h-1)+w*3, yb=yi*(h-1)+w, ub=ui*(h/2-1)+w;
    fill(y,yb+dy+8,0x5a); fill(yo,yb+dy+8,0x5a);
    fill(u,ub+du+8,0xc7); fill(uo,ub+du+8,0xc7);
    bool result=bgr24ToNv12(src+dx,sb,si,y+dy,yb,yi,u+du,ub,ui,w,h,range);
    bool legacy=old_bgr24(src+dx,sb,si,yo+dy,yb,yi,uo+du,ub,ui,w,h,range);
    return result && legacy && eq(y,yo,yb+dy+8) && eq(u,uo,ub+du+8);
}
extern "C" int camera_test(){
    // Exhaustive RGB triplets for both real old and new functions; 32 pixels
    // per NEON block, arbitrary distinct chroma patterns and channel order.
    // Each row pair covers 8192 unique RGB triplets. This verifies all
    // 16,777,216 luma values per range.
    for(unsigned range=0;range<2;++range){
        for(unsigned base=0;base<0x1000000u;base+=8192u){
            for(unsigned i=0;i<8192u;++i){
                uint32_t c=base+i;
                // Permute low bits into green and blend different channels
                // across adjacent pixels; exactly one visit per 24-bit RGB.
                c=((c*0x00d4ef2du)+0x003e183bu)&0x00ffffffu;
                src[i*3]=(uint8_t)c;src[i*3+1]=(uint8_t)(c>>8);src[i*3+2]=(uint8_t)(c>>16);
            }
            if(!run(4096,2,4096*3,4096,4096,0,0,0,(Bt601Range)range))return 1;
        }
    }
    // Independently exercise all even SIMD tails, unaligned spans, row
    // padding, historical exact width 4024, and randomized 2x2 chroma.
    for(unsigned i=0;i<1500;++i){
        unsigned w=2*(rnd()%130+1),h=2*(rnd()%7+1);
        unsigned si=w*3+(rnd()%19), yi=w+(rnd()%21), ui=w+(rnd()%19);
        unsigned dx=rnd()%16, dy=rnd()%16, du=rnd()%16;
        unsigned sb=si*(h-1)+w*3+dx;
        for(unsigned j=0;j<sb;++j)src[j]=(uint8_t)rnd();
        if(!run(w,h,si,yi,ui,dx,dy,du,(Bt601Range)(i&1)))return 2;
    }
    for(unsigned i=0;i<4024u*2u*3u;++i)src[i]=(uint8_t)rnd();
    if(!run(4024,2,4024*3,4096,4096,0,3,5,Bt601Range::Full))return 3;
    // Exact old rejection behavior with failed spans, aliasing, odd sizes,
    // and invalid numerical enum. No output mutation on any rejected case.
    fill(y,64,0x44);fill(u,64,0xa1);
    auto rejected=[&](const uint8_t*s,size_t sc,size_t ss,uint8_t*a,size_t ac,size_t as,
                        uint8_t*b,size_t bc,size_t bs,size_t w,size_t h,Bt601Range c){
        return !bgr24ToNv12(s,sc,ss,a,ac,as,b,bc,bs,w,h,c)&&
               !old_bgr24(s,sc,ss,a,ac,as,b,bc,bs,w,h,c);
    };
    if(!rejected(src,95,48,y,32,16,u,16,16,16,2,Bt601Range::Full) ||
       !rejected(src,96,47,y,32,16,u,16,16,16,2,Bt601Range::Full) ||
       !rejected(src,96,48,y,31,16,u,16,16,16,2,Bt601Range::Full) ||
       !rejected(src,96,48,y,32,16,u,15,16,16,2,Bt601Range::Full) ||
       !rejected(src,96,48,src+1,32,16,u,16,16,16,2,Bt601Range::Full) ||
       !rejected(src,96,48,y,32,16,y+1,16,16,16,2,Bt601Range::Full) ||
       !rejected(src,96,48,y,32,16,u,16,16,15,2,Bt601Range::Full) ||
       !rejected(src,96,48,y,32,16,u,16,16,16,1,Bt601Range::Full) ||
       !rejected(src,96,48,y,32,16,u,16,16,16,2,(Bt601Range)17))return 4;
    for(unsigned i=0;i<64;++i) if(y[i]!=0x44 || u[i]!=0xa1)return 5;
    return 0;
}
// Freestanding AArch64 entry, pure Linux SYS_exit; avoids Android loader.
extern "C" __attribute__((noreturn)) void _start(){
    register long x0 asm("x0")=camera_test();
    register long x8 asm("x8")=93;
    asm volatile("svc #0"::"r"(x0),"r"(x8):"memory");
    __builtin_unreachable();
}
