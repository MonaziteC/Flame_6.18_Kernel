// SPDX-License-Identifier: MIT
#include <string.h>
#include <errno.h>
#include <sys/stat.h>
struct __attribute__((packed)) flame_wire {
    int32_t version,numFds,numInts,fds[5];
    uint32_t strides[4], offsets[4], sizes[4], id,width,height,format,tiling;
    uint64_t modifier,flags;
    uint32_t magic,pixel_stride;
    int32_t droid_format;
    int64_t usage;
    uint32_t planes;
    uint64_t reserved,total;
};

static int flame_info(struct u_gralloc *unused,
                      struct u_gralloc_buffer_handle *h,
                      struct u_gralloc_buffer_basic_info *out)
{
    (void)unused;
    struct flame_wire v;
    struct stat st;
    if (!h || !out || !h->handle || h->handle->version != sizeof(native_handle_t) ||
        h->handle->numFds != 1 || h->handle->numInts != (int)(sizeof(v)/4)-4)
        return -EINVAL;
    memcpy(&v,h->handle,sizeof(v));
    if (v.magic!=0xABCDDCBA || !v.id || v.format!=0x34324241 || v.droid_format!=1 ||
        v.modifier || v.tiling || v.planes!=1 || v.offsets[0] || v.reserved ||
        (v.usage&0x400) || (v.flags&256) || !v.width || v.width>4096 ||
        !v.height || v.height>4096 || v.pixel_stride<v.width || v.pixel_stride>16384 ||
        v.strides[0]!=4*v.pixel_stride || v.sizes[0]<v.strides[0]*v.height ||
        v.sizes[0]!=v.total || fstat(v.fds[0],&st) || st.st_size!=(int64_t)v.total ||
        (h->hal_format>0 && h->hal_format!=1) ||
        (h->pixel_stride>0 && (uint32_t)h->pixel_stride!=v.pixel_stride))
        return -EINVAL;
    memset(out,0,sizeof(*out));
    out->num_planes=1;
    out->drm_fourcc=v.format;
    out->fds[0]=v.fds[0];
    out->strides[0]=v.strides[0];
    return 0;
}
