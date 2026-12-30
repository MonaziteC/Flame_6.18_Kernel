// SPDX-License-Identifier: LGPL-2.1-or-later
#include "flame_cros_layout.h"
#include <cros_gralloc_handle.h>
#include <limits>
#include <cstddef>
#include <sys/stat.h>

namespace flame_camera {
bool validateNvLayout(buffer_handle_t imported,const MapperMeta &meta,
                      uint32_t expectedFormat,uint64_t expectedWidth,uint64_t expectedHeight,
                      uint64_t requiredStride,NvLayout &result)
{
    if(!imported || imported->version != sizeof(native_handle_t) ||
       imported->numFds<2 || imported->numFds>3 || imported->numInts<0 ||
       imported->numInts > int(sizeof(cros_gralloc_handle)/sizeof(int)) ||
       sizeof(native_handle_t) + sizeof(int)*(std::size_t(imported->numFds)+std::size_t(imported->numInts)) != sizeof(cros_gralloc_handle))
        return false;
    auto *h=reinterpret_cast<const cros_gralloc_handle*>(imported);
    if(h->magic != 0xABCDDCBAu || h->num_planes != 2 ||
       uint32_t(imported->numFds) != h->num_planes + (h->reserved_region_size > 0) ||
       h->format != expectedFormat || meta.format != expectedFormat ||
       (expectedFormat!=kNv12 && expectedFormat!=kNv21) ||
       meta.modifier || h->format_modifier || meta.protectedContent ||
       (uint64_t(h->usage) & 0x400u) ||
       !expectedWidth || !expectedHeight || ((expectedWidth|expectedHeight)&1u) ||
       meta.width!=expectedWidth || meta.height!=expectedHeight ||
       h->width!=expectedWidth || h->height!=expectedHeight ||
       !meta.allocation || meta.allocation!=h->total_size)
        return false;
    NvLayout candidate{};
    struct stat st[2]{};
    for(std::size_t i=0;i<2;i++) {
        const auto &m=meta.plane[i];
        if(m.offset!=h->offsets[i] || m.stride!=h->strides[i] || m.size!=h->sizes[i] ||
           m.samplesW!=expectedWidth/(i+1) || m.samplesH!=expectedHeight/(i+1) ||
           m.bitIncrement != 8*(i+1) ||
           m.stride < expectedWidth || (requiredStride && m.stride!=requiredStride) ||
           m.size < expectedWidth ||
           (m.samplesH-1)>(m.size-expectedWidth)/m.stride ||
           m.offset>std::numeric_limits<uint64_t>::max()-m.size ||
           m.size>meta.allocation ||
           h->fds[i]<0 || fstat(h->fds[i],&st[i]) || st[i].st_size<=0 ||
           m.offset+m.size>uint64_t(st[i].st_size))
            return false;
        candidate.plane[i] = {h->fds[i],m.offset,m.stride,m.size};
    }
    // If planes refer to the same underlying allocation, their byte extents
    // must not overlap, even when the mapper transported duplicated fds.
    if(st[0].st_dev==st[1].st_dev && st[0].st_ino==st[1].st_ino) {
        const auto &y=candidate.plane[0], &uv=candidate.plane[1];
        if(y.offset<uv.offset+uv.size && uv.offset<y.offset+y.size) return false;
    }
    result=candidate;
    return true;
}
}
