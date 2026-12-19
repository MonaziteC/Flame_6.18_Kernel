// SPDX-License-Identifier: Apache-2.0
// Engineering subset for ordinary linear RGBA minigbm handles only.
// Never install as a system provider. No vendor metadata or reserved region.
#include <cstddef>
#include <cstdint>
#include <cstring>
#include <mutex>
#include <new>
#include <cerrno>
#include <fcntl.h>
#include <unistd.h>
#include <poll.h>
#include <linux/dma-buf.h>
#include <linux/sync_file.h>
#include <sys/ioctl.h>
#include <sys/stat.h>
#include <sys/mman.h>
#include "IMapper.h"
#include "cros_gralloc_handle.h"

namespace {
using H = cros_gralloc_handle;
using B = buffer_handle_t;
using E = AIMapper_Error;
constexpr E ok=AIMAPPER_ERROR_NONE, bad=AIMAPPER_ERROR_BAD_BUFFER,
    invalid=AIMAPPER_ERROR_BAD_VALUE, busy=AIMAPPER_ERROR_NO_RESOURCES,
    unsupported=AIMAPPER_ERROR_UNSUPPORTED;
constexpr int ints=(sizeof(H)-sizeof(native_handle_t))/sizeof(int)-1;
constexpr uint32_t rgba=0x34324241;
constexpr char standard[]="android.hardware.graphics.common.StandardMetadataType";
struct Entry {
    H h;
    void *map;
    uint64_t access;
    Entry *next;
};
std::mutex mutex;
Entry *head=nullptr;
Entry *find(B b) {
    for(auto e=head;e;e=e->next) if(&e->h==b) return e;
    return nullptr;
}
bool sync_fd(int fd,uint64_t flags) {
    dma_buf_sync s={flags};
    int r;
    do r=ioctl(fd,DMA_BUF_IOCTL_SYNC,&s); while(r<0 && errno==EINTR);
    return r==0;
}
E acquire(B raw,B *out) {
    *out=nullptr;
    if(raw->version!=sizeof(native_handle_t)||(raw->numFds!=1&&raw->numFds!=2)||raw->numInts!=ints+1-raw->numFds) return bad;
    H h{};
    memcpy(&h,raw,sizeof h);
    if(h.magic!=0xABCDDCBA || h.num_planes!=1 || h.format!=rgba || h.droid_format!=1 ||
       h.format_modifier || h.tiling || h.offsets[0] ||
       bool(h.reserved_region_size)!=(h.numFds==2) || h.reserved_region_size>=h.total_size ||
       (h.usage&0x400) || (h.use_flags&256) || !h.width || !h.height ||
       h.width>16384 || h.height>16384 || h.pixel_stride<h.width ||
       uint64_t(h.pixel_stride)*4!=h.strides[0] ||
       uint64_t(h.strides[0])*h.height>h.sizes[0] || h.sizes[0]>h.total_size-h.reserved_region_size ||
       h.total_size>UINT32_MAX) return bad;
    int fd=fcntl(h.fds[0],F_DUPFD_CLOEXEC,0);
    if(fd<0) return bad;
    // Require a real DMA-BUF. Query its size and pollable reservation fences.
    dma_buf_export_sync_file check{DMA_BUF_SYNC_READ,-1};
    if(lseek(fd,0,SEEK_END)<off_t(h.total_size-h.reserved_region_size) || lseek(fd,0,SEEK_SET)<0 ||
       ioctl(fd,DMA_BUF_IOCTL_EXPORT_SYNC_FILE,&check)<0) {close(fd);return bad;}
    close(check.fd);
    // Preserve the separate minigbm metadata fd, never map it as pixels.
    int extra=-1;
    if(h.numFds==2) {
        extra=fcntl(h.fds[1],F_DUPFD_CLOEXEC,0);
        struct stat st{};
        if(extra<0 || fstat(extra,&st) || !S_ISREG(st.st_mode) ||
           st.st_size<off_t(h.reserved_region_size)) {
            if(extra>=0) close(extra);
            close(fd);
            return bad;
        }
    }
    auto e=new(std::nothrow) Entry{};
    if(!e) {if(extra>=0)close(extra);close(fd);return busy;}
    e->h=h; e->h.fds[0]=fd;e->h.fds[1]=extra;
    std::lock_guard<std::mutex> guard(mutex);
    e->next=head;head=e;*out=&e->h;
    return ok;
}
E release(B b) {
    std::lock_guard<std::mutex> guard(mutex);
    for(Entry **p=&head;*p;p=&(*p)->next) if(&(*p)->h==b) {
        auto e=*p;
        if(e->map) return busy;
        *p=e->next;close(e->h.fds[0]);if(e->h.numFds==2)close(e->h.fds[1]);delete e;
        return ok;
    }
    return bad;
}
E transport(B b,uint32_t *fds,uint32_t *n) {
    std::lock_guard<std::mutex> guard(mutex);
    auto e=find(b);if(!e) return bad;
    *fds=e->h.numFds;*n=e->h.numInts;return ok;
}
E lockBuffer(B b,uint64_t use,ARect r,int fence,void **out) {
    *out=nullptr;
    if(fence>=0) {
        pollfd p={fence,POLLIN,0};
        sync_file_info info{};
        bool ready=poll(&p,1,3000)==1 && (p.revents&POLLIN) &&
            ioctl(fence,SYNC_IOC_FILE_INFO,&info)==0 && info.status==1;
        close(fence);
        if(!ready) return busy;
    } else if(fence!=-1) return invalid;
    std::lock_guard<std::mutex> guard(mutex);
    auto e=find(b); if(!e) return bad;
    if(e->map) return busy;
    auto &h=e->h;
    if(!use || (use&~0x33ULL) || (use&3)==1 || (use&48)==16 ||
       (use & h.usage)!=use) return invalid;
    if(r.left||r.top||r.right||r.bottom) {
        if(r.left<0||r.top<0||r.right<=r.left||r.bottom<=r.top||
           uint32_t(r.right)>h.width||uint32_t(r.bottom)>h.height) return invalid;
    }
    int prot=(use&3?PROT_READ:0)|(use&48?PROT_WRITE:0);
    void *ptr=mmap(nullptr,h.sizes[0],prot,MAP_SHARED,h.fds[0],0);
    if(ptr==MAP_FAILED) return busy;
    auto flags=(use&3?DMA_BUF_SYNC_READ:0)|(use&48?DMA_BUF_SYNC_WRITE:0);
    if(!sync_fd(h.fds[0],flags|DMA_BUF_SYNC_START)) {munmap(ptr,h.sizes[0]);return busy;}
    e->map=ptr;e->access=flags;*out=ptr;return ok;
}
E unlockBuffer(B b,int *fence) {
    *fence=-1;
    std::lock_guard<std::mutex> guard(mutex);
    auto e=find(b); if(!e) return bad;
    if(!e->map) return invalid;
    bool done=sync_fd(e->h.fds[0],e->access|DMA_BUF_SYNC_END);
    int rc=munmap(e->map,e->h.sizes[0]);e->map=nullptr;
    return done&&!rc?ok:busy;
}
E resync(B b) {
    std::lock_guard<std::mutex> guard(mutex);
    auto e=find(b); if(!e) return bad;
    if(!e->map) return invalid;
    return sync_fd(e->h.fds[0],e->access|DMA_BUF_SYNC_END)&&
           sync_fd(e->h.fds[0],e->access|DMA_BUF_SYNC_START)?ok:busy;
}
#define FIELD(k) {{standard,k},nullptr,true,false,{}}
constexpr AIMapper_MetadataTypeDescription fields[]={
    FIELD(1),FIELD(3),FIELD(4),FIELD(5),FIELD(6),FIELD(7),FIELD(8),
    FIELD(9),FIELD(10),FIELD(11),FIELD(15),FIELD(23)};
int32_t encode(const H& h,int64_t key,void *dest,size_t capacity) {
    if(key==15) {
        // Android 17 StandardMetadataType.PLANE_LAYOUTS wire format.
        char bytes[640]; size_t pos=0;
        auto number=[&](int64_t x){memcpy(bytes+pos,&x,8);pos+=8;};
        auto name=[&](const char *str){size_t len=strlen(str);number(len);memcpy(bytes+pos,str,len);pos+=len;};
        name(standard);number(key);number(1);number(4);
        const int64_t channels[]={1024,2048,4096,1073741824};
        for(int i=0;i<4;i++) {
            name("android.hardware.graphics.common.PlaneLayoutComponentType");
            number(channels[i]);number(i*8);number(8);
        }
        number(0);number(32);number(h.strides[0]);number(h.width);number(h.height);
        number(h.sizes[0]);number(1);number(1);
        if(dest&&capacity>=pos)memcpy(dest,bytes,pos);
        return int32_t(pos);
    }
    uint64_t v;
    size_t n=8;
    switch(key) {
        case 1:v=h.id;break;case 3:v=h.width;break;case 4:v=h.height;break;
        case 5:v=1;break;case 6:v=h.droid_format;n=4;break;
        case 7:v=h.format;n=4;break;case 8:v=h.format_modifier;break;
        case 9:v=h.usage;break;case 10:v=h.total_size;break;
        case 11:v=0;break;case 23:v=h.pixel_stride;n=4;break;
        default:return -unsupported;
    }
    const int64_t len=sizeof(standard)-1;
    int32_t need=16+len+n;
    if(dest&&capacity>=size_t(need)) {
        auto p=static_cast<char*>(dest);
        memcpy(p,&len,8);memcpy(p+8,standard,len);memcpy(p+8+len,&key,8);
        memcpy(p+16+len,&v,n);
    }
    return need;
}
int32_t get(B b,int64_t key,void *dest,size_t cap) {
    std::lock_guard<std::mutex> guard(mutex);
    auto e=find(b);return e?encode(e->h,key,dest,cap):-bad;
}
AIMapper make() {
    AIMapper a{};a.version=AIMAPPER_VERSION_5;
    auto& m=a.v5;
    m.importBuffer=acquire;m.freeBuffer=release;m.getTransportSize=transport;
    m.lock=lockBuffer;m.unlock=unlockBuffer;m.flushLockedBuffer=resync;m.rereadLockedBuffer=resync;
    m.getStandardMetadata=get;
    m.getMetadata=[](B b,AIMapper_MetadataType k,void *d,size_t c)->int32_t{
        return strcmp(k.name,standard)?-unsupported:get(b,k.value,d,c);
    };
    m.listSupportedMetadataTypes=[](const AIMapper_MetadataTypeDescription **out,size_t *n){
        *out=fields;*n=sizeof(fields)/sizeof(fields[0]);return ok;
    };
    m.setMetadata=[](B,AIMapper_MetadataType,const void*,size_t){return unsupported;};
    m.setStandardMetadata=[](B,int64_t,const void*,size_t){return unsupported;};
    m.getReservedRegion=[](B,void **p,uint64_t *n){*p=nullptr;*n=0;return unsupported;};
    m.dumpBuffer=[](B b,AIMapper_DumpBufferCallback cb,void *ctx){
        H copy{};
        {std::lock_guard<std::mutex> guard(mutex);auto e=find(b);if(!e)return bad;copy=e->h;}
        for(auto &f:fields) {
            char bytes[640];auto n=encode(copy,f.metadataType.value,bytes,sizeof bytes);
            cb(ctx,f.metadataType,bytes,n);
        }
        return ok;
    };
    m.dumpAllBuffers=[](AIMapper_BeginDumpBufferCallback,AIMapper_DumpBufferCallback,void*){return unsupported;};
    return a;
}
}
extern "C" {
__attribute__((visibility("default"))) uint32_t ANDROID_HAL_MAPPER_VERSION=5;
__attribute__((visibility("default"))) AIMapper_Error AIMapper_loadIMapper(AIMapper **out) {
    static AIMapper mapper=make();*out=&mapper;return ok;
}
}
