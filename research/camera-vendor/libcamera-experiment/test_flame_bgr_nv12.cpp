// SPDX-License-Identifier: LGPL-2.1-or-later
#include "flame_bgr_nv12.h"
#include <array>
#include <cassert>
#include <climits>
#include <cstdio>
#include <limits>
using flame_camera::Bt601Range;
using flame_camera::bgr24ToNv12;
int main()
{
    // Stride-aware 2x2 BGR pixels; last two bytes per row are padding.
    std::array<uint8_t, 16> src{};
    std::array<uint8_t, 10> y{};
    std::array<uint8_t, 8> uv{};
    auto run = [&](Bt601Range range) {
        y.fill(0x9d); uv.fill(0x9d);
        assert(bgr24ToNv12(src.data(),src.size(),8,y.data(),y.size(),4,
                          uv.data(),uv.size(),4,2,2,range));
        for(unsigned int i:{2u,3u,6u,7u,8u,9u}) assert(y[i] == 0x9d);
        for(unsigned int i:{2u,3u,4u,5u,6u,7u}) assert(uv[i] == 0x9d);
    };
    auto uniform = [&](int B,int G,int R) {
        for(size_t p:{0u,3u,8u,11u}){src[p]=B;src[p+1]=G;src[p+2]=R;}
    };
    auto expect = [&](int Y,int U,int V){
        for(unsigned int i:{0u,1u,4u,5u}) assert(y[i] == Y);
        assert(uv[0] == U && uv[1] == V);
    };
    uniform(0,0,0);run(Bt601Range::Limited);expect(16,128,128);
    uniform(255,255,255);run(Bt601Range::Limited);expect(235,128,128);
    uniform(0,0,255);run(Bt601Range::Limited);expect(82,90,240);
    uniform(255,0,0);run(Bt601Range::Limited);expect(41,240,110);
    uniform(0,0,0);run(Bt601Range::Full);expect(0,128,128);
    uniform(255,255,255);run(Bt601Range::Full);expect(255,128,128);
    uniform(0,0,255);run(Bt601Range::Full);expect(77,85,255);
    uniform(255,0,0);run(Bt601Range::Full);expect(29,255,107);
    // Four different pixels average to neutral gray in chroma space.
    src={0,0,255, 0,255,0, 0xaa,0xaa, 255,0,0, 255,255,255, 0xaa,0xaa};
    run(Bt601Range::Full);
    assert(y[0]==77 && y[1]==149 && y[4]==29 && y[5]==255);
    assert(uv[0]==128 && uv[1]==128);
    auto oldY=y;auto oldUV=uv;
    assert(!bgr24ToNv12(src.data(),src.size(),8,y.data(),5,4,uv.data(),uv.size(),4,2,2,Bt601Range::Full));
    assert(!bgr24ToNv12(src.data(),src.size(),8,y.data(),y.size(),4,uv.data(),uv.size(),4,2,1,Bt601Range::Full));
    assert(!bgr24ToNv12(src.data(),src.size(),8,y.data(),y.size(),4,y.data(),y.size(),4,2,2,Bt601Range::Full));
    assert(!bgr24ToNv12(src.data(),src.size(),8,y.data(),y.size(),4,uv.data(),uv.size(),4,std::numeric_limits<size_t>::max()-1,2,Bt601Range::Full));
    assert(y==oldY && uv==oldUV);
    puts("PASS BT.601 full/limited, channel order, 2x2 chroma, padded rows, rejection without writes");
}
