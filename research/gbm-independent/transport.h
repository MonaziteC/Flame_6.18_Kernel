// SPDX-License-Identifier: Apache-2.0
#pragma once
#include <cstdint>
#include <cstring>
#include <limits>
#include "cros_gralloc_handle.h"

namespace flame {
constexpr uint32_t abgr=0x34324241;
inline bool supported(int32_t w,int32_t h,int32_t layers,int32_t fmt,uint64_t usage) {
    // Only linear RGBA, CPU read/write, GPU texture/render, overlay and client target.
    constexpr uint64_t allowed=0x33|0x100|0x200|0x800|0x1000;
    return w>0 && h>0 && w<=4096 && h<=4096 && layers==1 && fmt==1 &&
        !(usage&~allowed) && (usage&3)!=1 && (usage&48)!=16;
}
// fd ownership remains with the caller. No process-local pointers in transport.
inline bool pack(cros_gralloc_handle& out,int fd,uint32_t id,uint32_t w,uint32_t h,
                 uint32_t pitch,uint64_t capacity,uint64_t usage) {
    if(!supported(w,h,1,1,usage)||fd<0||!id||pitch%4||pitch/4<w||
        capacity<uint64_t(pitch)*h||capacity>UINT32_MAX) return false;
    cros_gralloc_handle v{};
    v.version=sizeof(native_handle_t); v.numFds=1;
    v.numInts=(sizeof(v)-sizeof(native_handle_t))/sizeof(int)-1;
    for(int i=0;i<DRV_MAX_FDS;i++) v.fds[i]=-1;
    v.fds[0]=fd; v.magic=0xABCDDCBA; v.id=id;
    v.num_planes=1; v.droid_format=1; v.format=abgr;
    v.width=w; v.height=h; v.pixel_stride=pitch/4;
    v.strides[0]=pitch; v.sizes[0]=v.total_size=capacity;
    v.usage=usage;
    out=v;
    return true;
}
}
