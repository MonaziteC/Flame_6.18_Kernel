// SPDX-License-Identifier: LGPL-2.1-or-later
#pragma once
#include <cstdint>
#include <cstddef>
#include <limits>
namespace flame_raw {
inline bool extent(size_t stride, size_t row, size_t height, size_t length)
{
    return row && height && stride >= row &&
           height - 1 <= (SIZE_MAX - row) / stride &&
           (height - 1) * stride + row <= length;
}
/* MIPI CSI-2 RAW10: 4 MSB bytes plus one byte containing four 2-bit LSBs.
 * Right-justify the original 10-bit values in little-endian uint16 containers.
 * No Bayer phase change, scaling, clipping, gamma or color correction. */
inline bool unpack10(const uint8_t *src,size_t inputBytes,size_t inStride,
                     uint8_t *dst,size_t outputBytes,size_t outStride,
                     size_t width,size_t height)
{
    if(!src||!dst||!width||width%4||!height||width>SIZE_MAX/2)
        return false;
    size_t inRow=width/4*5,outRow=width*2;
    if(!extent(inStride,inRow,height,inputBytes)||
       !extent(outStride,outRow,height,outputBytes))return false;
    uintptr_t a=reinterpret_cast<uintptr_t>(src), b=reinterpret_cast<uintptr_t>(dst);
    if(a>UINTPTR_MAX-inputBytes||b>UINTPTR_MAX-outputBytes||
       !(a+inputBytes<=b||b+outputBytes<=a))return false;
    for(size_t y=0;y<height;y++){
        const uint8_t *s=src+y*inStride;
        uint8_t *d=dst+y*outStride;
        for(size_t x=0;x<width;x+=4,s+=5,d+=8){
            const uint8_t low=s[4];
            for(size_t i=0;i<4;i++){
                uint16_t p=(uint16_t(s[i])<<2)|((low>>(2*i))&3);
                d[2*i]=uint8_t(p);d[2*i+1]=uint8_t(p>>8);
            }
        }
    }
    return true;
}
inline bool copy16(const uint8_t *src,size_t srcBytes,size_t srcStride,
                   uint8_t *dst,size_t dstBytes,size_t dstStride,
                   size_t width,size_t height)
{
    if(!src||!dst||!width||width>SIZE_MAX/2)return false;
    const size_t row=width*2;
    if(!extent(srcStride,row,height,srcBytes)||!extent(dstStride,row,height,dstBytes))return false;
    const uintptr_t a=reinterpret_cast<uintptr_t>(src),b=reinterpret_cast<uintptr_t>(dst);
    if(a>UINTPTR_MAX-srcBytes||b>UINTPTR_MAX-dstBytes||!(a+srcBytes<=b||b+dstBytes<=a))return false;
    for(size_t y=0;y<height;y++)for(size_t i=0;i<row;i++)dst[y*dstStride+i]=src[y*srcStride+i];
    return true;
}
}
