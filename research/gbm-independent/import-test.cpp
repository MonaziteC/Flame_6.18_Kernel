// SPDX-License-Identifier: MIT
#include "transport.h"
#include <cassert>
#include <sys/mman.h>
#include <unistd.h>
struct u_gralloc;
struct u_gralloc_buffer_handle { const native_handle_t *handle; int hal_format,pixel_stride; };
struct u_gralloc_buffer_basic_info {
    uint32_t drm_fourcc;
    uint64_t modifier;
    int num_planes,fds[4],offsets[4],strides[4];
};
#include "../independent/flame.h"
static_assert(sizeof(flame_wire)==sizeof(cros_gralloc_handle));
int main(){
    int fd=memfd_create("rgba",MFD_CLOEXEC);
    constexpr int bytes=4352*2280;
    assert(fd>=0 && !ftruncate(fd,bytes+2048));
    cros_gralloc_handle h{};
    assert(flame::pack(h,fd,1,1080,2280,4352,bytes+2048,0x1b00));
    u_gralloc_buffer_handle in{&h,1,1088};
    u_gralloc_buffer_basic_info out{};
    auto check=[&]{return flame_info(nullptr,&in,&out);};
    assert(!check() && out.num_planes==1 && out.fds[0]==fd &&
           out.drm_fourcc==flame::abgr && !out.modifier && out.strides[0]==4352);
    h.usage|=0x400;assert(check());h.usage=0x1b00;
    h.format_modifier=1;assert(check());h.format_modifier=0;
    h.numInts--;assert(check());h.numInts++;
    in.pixel_stride=1080;assert(check());in.pixel_stride=1088;
    assert(!ftruncate(fd,bytes-1) && check());
    close(fd);
}
