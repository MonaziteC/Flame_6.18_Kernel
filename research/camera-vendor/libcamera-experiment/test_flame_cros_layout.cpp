// SPDX-License-Identifier: LGPL-2.1-or-later
#include "flame_cros_layout.h"
#include <cros_gralloc_handle.h>
#include <sys/mman.h>
#include <unistd.h>
#include <cassert>
#include <cstdio>
using namespace flame_camera;
int main(){
    int fd=memfd_create("fixture-not-a-camera",MFD_CLOEXEC);assert(fd>=0 && !ftruncate(fd,8192));
    int uv=dup(fd);assert(uv>=0);
    cros_gralloc_handle h{};
    h.version=sizeof(native_handle_t);h.numFds=2;
    h.numInts=(sizeof(h)-sizeof(native_handle_t))/sizeof(int)-2;
    h.magic=0xABCDDCBA;h.num_planes=2;h.width=64;h.height=4;
    h.format=kNv12;h.total_size=8192;h.fds[0]=fd;h.fds[1]=uv;
    h.strides[0]=128;h.strides[1]=128;h.offsets[0]=0;h.offsets[1]=4096;
    h.sizes[0]=512;h.sizes[1]=256;
    MapperMeta m{kNv12,0,64,4,8192,0,{{{0,128,512,64,4,8},{4096,128,256,32,2,16}}}};
    NvLayout out{};
    auto test=[&](uint64_t stride){return validateNvLayout(&h,m,kNv12,64,4,stride,out);};
    assert(test(128));assert(out.plane[1].fd==uv && out.plane[1].offset==4096 && out.plane[1].stride==128);
    assert(!test(64));assert(test(0)); // padded stride OK only on stride-aware path
    m.format=kNv21;assert(!test(128));m.format=kNv12;
    m.modifier=1;assert(!test(0));m.modifier=0;
    m.protectedContent=1;assert(!test(0));m.protectedContent=0;
    h.usage=0x400;assert(!test(0));h.usage=0;
    h.numInts--;assert(!test(0));h.numInts++;
    h.offsets[1]=128;m.plane[1].offset=128;assert(!test(0));
    h.offsets[1]=4096;m.plane[1].offset=4096;
    m.plane[1].stride=64;assert(!test(0));m.plane[1].stride=128;
    m.plane[1].size=128;h.sizes[1]=128;assert(!test(0));m.plane[1].size=256;h.sizes[1]=256;
    assert(!ftruncate(fd,4300));assert(!test(0));assert(!ftruncate(fd,8192));assert(test(128));
    close(uv);assert(!test(0));close(fd);
    puts("PASS imported-handle/mapper metadata equality, true padded strides, plane fd/extent, protected/modifier/alias/rejection");
}
