// SPDX-License-Identifier: LGPL-2.1-or-later
// Pixel 4 vendor-only implementation using the exact AOSP Mapper5 stable-C
// ABI. No private handle casting or platform C++ objects cross the HAL ABI.
#include "flame_mapper5_bridge.h"

#include <android/hardware/graphics/mapper/utils/IMapperMetadataTypes.h>
#include <aidl/android/hardware/graphics/common/PlaneLayoutComponentType.h>
#include <array>
#include <atomic>
#include <dlfcn.h>
#include <errno.h>
#include <limits.h>
#include <new>
#include <stdint.h>
#include <string.h>
#include <unistd.h>

namespace gm=android::hardware::graphics::mapper;
namespace gc=aidl::android::hardware::graphics::common;
using gm::MetadataReader;
using gm::StandardMetadata;
using gm::StandardMetadataType;
using gm::BufferUsage;
using gm::PixelFormat;
using gm::PlaneLayout;

struct FlameMapperToken {
    AIMapper *mapper;
    buffer_handle_t imported;
    bool locked;
};

namespace {
constexpr uint32_t fourcc(char a,char b,char c,char d)
{
    return uint32_t(a)|(uint32_t(b)<<8)|(uint32_t(c)<<16)|(uint32_t(d)<<24);
}
constexpr uint32_t nv12=fourcc('N','V','1','2'), nv21=fourcc('N','V','2','1'),
                   r8=fourcc('R','8',' ',' ');
constexpr uint64_t cpu_write=static_cast<uint64_t>(BufferUsage::CPU_WRITE_OFTEN);
constexpr uint64_t cpu_write_mask=static_cast<uint64_t>(BufferUsage::CPU_WRITE_MASK);
constexpr uint64_t protected_usage=static_cast<uint64_t>(BufferUsage::PROTECTED);
constexpr char componentName[]="android.hardware.graphics.common.PlaneLayoutComponentType";
/* A failed mapper release has unknown ownership. Do not repeatedly leak
 * imports or continue CPU access after such a fault. */
std::atomic_bool mapperPoisoned{false};

int asErrno(AIMapper_Error e)
{
    switch (e) {
    case AIMAPPER_ERROR_NONE: return 0;
    case AIMAPPER_ERROR_BAD_DESCRIPTOR: case AIMAPPER_ERROR_BAD_BUFFER:
    case AIMAPPER_ERROR_BAD_VALUE: return -EINVAL;
    case AIMAPPER_ERROR_NO_RESOURCES: return -ENOMEM;
    case AIMAPPER_ERROR_UNSUPPORTED: return -ENOTSUP;
    default: return -EIO;
    }
}

AIMapper *loadMapper()
{
    /* This vendor file is present in the issued F6/F15 vendor base. Remain
     * fail-closed if that library cannot be loaded in the existing camera
     * HAL linker namespace. Never change the allocator or security policy. */
    static AIMapper *mapper=[]()->AIMapper *{
        void *so=dlopen("/vendor/lib64/hw/mapper.minigbm.so",RTLD_NOW|RTLD_LOCAL);
        if (!so) return nullptr;
        using Load=AIMapper_Error(*)(AIMapper **);
        auto load=reinterpret_cast<Load>(dlsym(so,"AIMapper_loadIMapper"));
        AIMapper *m=nullptr;
        if (!load || load(&m)!=AIMAPPER_ERROR_NONE || !m ||
            m->version!=AIMAPPER_VERSION_5 || !m->v5.importBuffer ||
            !m->v5.freeBuffer || !m->v5.getStandardMetadata ||
            !m->v5.lock || !m->v5.unlock) {
            dlclose(so);
            return nullptr;
        }
        /* Retain the DSO for the entire process lifetime; tokens cannot
         * outlive its stable-C function table. */
        return m;
    }();
    return mapper;
}

template <StandardMetadataType T>
bool scalar(AIMapper *m,buffer_handle_t b,typename StandardMetadata<T>::value_type &out)
{
    std::array<uint8_t,128> bytes{};
    const int32_t n=m->v5.getStandardMetadata(b,static_cast<int64_t>(T),
                                              bytes.data(),bytes.size());
    if (n<=0 || uint32_t(n)>bytes.size()) return false;
    using Value=typename StandardMetadata<T>::value_type;
    using Header=typename StandardMetadata<T>::Header;
    MetadataReader reader(bytes.data(),n);
    reader.template checkHeader<Header>();
    if constexpr (std::is_enum_v<Value>) {
        std::underlying_type_t<Value> v{};
        reader.read(v);
        out=static_cast<Value>(v);
    } else {
        reader.read(out);
    }
    return reader.ok() && reader.remaining()==0;
}

bool planes(AIMapper *m,buffer_handle_t b,std::array<PlaneLayout,2> &out,size_t &count)
{
    constexpr auto T=StandardMetadataType::PLANE_LAYOUTS;
    std::array<uint8_t,2048> bytes{};
    int32_t n=m->v5.getStandardMetadata(b,static_cast<int64_t>(T),bytes.data(),bytes.size());
    if (n<=0 || uint32_t(n)>bytes.size()) return false;
    MetadataReader reader(bytes.data(),n);
    reader.checkHeader<typename StandardMetadata<T>::Header>();
    int64_t np=0;
    reader.read(np);
    // Restrict before allocation. Upstream decoder otherwise reserves using
    // unchecked counts; metadata is validated here before CPU access.
    if (!reader.ok()||np<1||np>2) return false;
    count=static_cast<size_t>(np);
    for (size_t i=0;i<count;++i) {
        auto &p=out[i];
        int64_t nc=0;
        reader.read(nc);
        if (!reader.ok()||nc<0||nc>3) return false;
        p.components.clear();
        for (int j=0;j<nc;j++) {
            auto &c=p.components.emplace_back();
            reader.read(c.type).read(c.offsetInBits).read(c.sizeInBits);
            if (!reader.ok()||c.type.name.size()>96) return false;
        }
        reader.read(p.offsetInBytes).read(p.sampleIncrementInBits)
              .read(p.strideInBytes).read(p.widthInSamples).read(p.heightInSamples)
              .read(p.totalSizeInBytes).read(p.horizontalSubsampling).read(p.verticalSubsampling);
        if (!reader.ok()) return false;
    }
    return reader.ok() && reader.remaining()==0;
}

struct Meta {
    uint64_t w{},h{},layers{},allocation{},protectedContent{},modifier{};
    BufferUsage usage{};
    uint32_t format{};
    PixelFormat requested{};
    std::array<PlaneLayout,2> plane{};
    size_t count{};
};
bool query(AIMapper *m,buffer_handle_t b,Meta &a)
{
    return scalar<StandardMetadataType::WIDTH>(m,b,a.w)&&
           scalar<StandardMetadataType::HEIGHT>(m,b,a.h)&&
           scalar<StandardMetadataType::LAYER_COUNT>(m,b,a.layers)&&a.layers==1&&
           scalar<StandardMetadataType::ALLOCATION_SIZE>(m,b,a.allocation)&&a.allocation&&
           scalar<StandardMetadataType::PROTECTED_CONTENT>(m,b,a.protectedContent)&&!a.protectedContent&&
           scalar<StandardMetadataType::USAGE>(m,b,a.usage)&&
           !(static_cast<uint64_t>(a.usage)&protected_usage)&&
           (static_cast<uint64_t>(a.usage)&cpu_write_mask)==cpu_write&&
           scalar<StandardMetadataType::PIXEL_FORMAT_MODIFIER>(m,b,a.modifier)&&!a.modifier&&
           scalar<StandardMetadataType::PIXEL_FORMAT_FOURCC>(m,b,a.format)&&
           scalar<StandardMetadataType::PIXEL_FORMAT_REQUESTED>(m,b,a.requested)&&
           planes(m,b,a.plane,a.count);
}
bool within(const PlaneLayout &p,uint64_t rowBytes,uint64_t rows,uint64_t pixels,
            uint64_t increment,uint64_t allocation,uint64_t &logical)
{
    if (!rowBytes||!rows||!pixels||p.offsetInBytes<0||p.strideInBytes<=0||
        p.totalSizeInBytes<=0||p.widthInSamples<=0||p.heightInSamples<=0||
        p.sampleIncrementInBits<=0) return false;
    const uint64_t off=p.offsetInBytes,size=p.totalSizeInBytes,stride=p.strideInBytes;
    if (off>allocation||size>allocation-off||
        uint64_t(p.sampleIncrementInBits)!=increment||
        uint64_t(p.widthInSamples)!=pixels||uint64_t(p.heightInSamples)!=rows||
        stride<rowBytes||rows-1>(UINT64_MAX-rowBytes)/stride) return false;
    logical=(rows-1)*stride+rowBytes;
    return logical<=size&&logical<=SIZE_MAX&&stride<=SIZE_MAX;
}
bool noOverlap(const PlaneLayout &a,const PlaneLayout &b)
{
    const uint64_t aoff=a.offsetInBytes,asize=a.totalSizeInBytes,
                   boff=b.offsetInBytes,bsize=b.totalSizeInBytes;
    return aoff+asize<=boff||boff+bsize<=aoff;
}
bool component(const PlaneLayout &p,gc::PlaneLayoutComponentType type,int64_t offset)
{
    unsigned matches=0;
    for (const auto &c:p.components) {
        if (c.type.name!=componentName || c.type.value!=static_cast<int64_t>(type))
            continue;
        matches++;
        if (c.offsetInBits!=offset||c.sizeInBits!=8) return false;
    }
    return matches==1;
}
int fail(FlameMapperToken *t,int rc)
{
    // Called only before a successful lock. No release fence exists.
    if (t->mapper->v5.freeBuffer(t->imported)!=AIMAPPER_ERROR_NONE)
        mapperPoisoned.store(true);
    delete t;
    return rc;
}
}

extern "C" __attribute__((visibility("default")))
int flame_mapper5_lock(const native_handle_t *raw,uint32_t width,uint32_t height,
                       uint32_t kind,uint64_t maxBlobBytes,FlameMapperToken **token,
                       FlameMapperCpuLayout *layout)
{
    if (!token||!layout) return -EINVAL;
    *token=nullptr;
    memset(layout,0,sizeof(*layout));
    if (!raw||!width||!height||width>INT_MAX||height>INT_MAX||
        (kind!=FLAME_MAPPER_NV&&kind!=FLAME_MAPPER_BLOB)) return -EINVAL;
    if (mapperPoisoned.load()) return -EIO;
    auto *m=loadMapper();
    if (!m) return -ENOTSUP;
    auto *t=new(std::nothrow) FlameMapperToken{m,nullptr,false};
    if (!t) return -ENOMEM;
    int rc=asErrno(m->v5.importBuffer(raw,&t->imported));
    if (rc||!t->imported) {delete t;return rc?rc:-EINVAL;}
    Meta a;
    try {
        if (!query(m,t->imported,a)) return fail(t,-ENOTSUP);
    } catch (const std::bad_alloc &) { return fail(t,-ENOMEM); }
      catch (...) { return fail(t,-EIO); }
    FlameMapperCpuLayout o{};
    o.width=width;o.height=height;o.kind=kind;
    ARect region{0,0,int32_t(width),int32_t(height)};
    if (kind==FLAME_MAPPER_NV) {
        using C=gc::PlaneLayoutComponentType;
        if (a.w!=width||a.h!=height||(width&1)||(height&1)||
            (a.format!=nv12&&a.format!=nv21)||a.count!=2 ||
            (a.requested!=PixelFormat::YCBCR_420_888 &&
             a.requested!=PixelFormat::IMPLEMENTATION_DEFINED) ||
            a.plane[0].horizontalSubsampling!=1||a.plane[0].verticalSubsampling!=1||
            a.plane[1].horizontalSubsampling!=2||a.plane[1].verticalSubsampling!=2||
            a.plane[0].components.size()!=1||a.plane[1].components.size()!=2||
            !component(a.plane[0],C::Y,0)||
            !component(a.plane[1],C::CB,a.format==nv12?0:8)||
            !component(a.plane[1],C::CR,a.format==nv12?8:0)||
            !within(a.plane[0],width,height,width,8,a.allocation,o.length[0])||
            !within(a.plane[1],width,height/2,width/2,16,a.allocation,o.length[1])||
            !noOverlap(a.plane[0],a.plane[1])) return fail(t,-ENOTSUP);
        o.stride[0]=a.plane[0].strideInBytes;
        o.stride[1]=a.plane[1].strideInBytes;
        o.chroma_order=a.format==nv12?FLAME_MAPPER_NV12:FLAME_MAPPER_NV21;
    } else {
        uint64_t logical=0;
        if (a.requested!=PixelFormat::BLOB||a.format!=r8||a.h!=1||!a.w||
            a.w>maxBlobBytes||a.w>INT_MAX||a.count!=1||a.plane[0].offsetInBytes!=0||
            a.plane[0].horizontalSubsampling!=1||a.plane[0].verticalSubsampling!=1||
            a.plane[0].components.size()!=1||
            !component(a.plane[0],gc::PlaneLayoutComponentType::R,0)||
            !within(a.plane[0],a.w,1,a.w,8,a.allocation,logical)||logical!=a.w)
            return fail(t,-ENOTSUP);
        region.right=int32_t(a.w);region.bottom=1;
        o.length[0]=a.w;
        o.stride[0]=a.plane[0].strideInBytes;
    }
    // Mapper5 CPU lock returns allocation-base address. The official AOSP
    // Gralloc5 lockYCbCr interprets plane/component offsets relative to this
    // address. We already validated exact standard components and ranges.
    void *base=nullptr;
    rc=asErrno(m->v5.lock(t->imported,cpu_write,region,-1,&base));
    if (rc) return fail(t,rc);
    t->locked=true;
    const uintptr_t start=reinterpret_cast<uintptr_t>(base);
    if (!start||a.allocation>UINTPTR_MAX-start) {
        // The mapper successfully locked this import; caller must finish
        // it even though no CPU pointer is usable. Transfer token so the
        // real release fence reaches the framework with the ERROR buffer.
        *token=t;
        return -EFAULT;
    }
    for (size_t i=0;i<a.count;i++)
        o.plane[i]=reinterpret_cast<uint8_t *>(start+uint64_t(a.plane[i].offsetInBytes));
    *layout=o;
    *token=t;
    return 0;
}

extern "C" __attribute__((visibility("default")))
int flame_mapper5_unlock(FlameMapperToken *t,int *release_fence)
{
    if (release_fence) *release_fence=-1;
    if (!t) return -EINVAL;
    int fence=-1;
    int rc=t->locked?asErrno(t->mapper->v5.unlock(t->imported,&fence)):-EINVAL;
    int freeRc=asErrno(t->mapper->v5.freeBuffer(t->imported));
    if (rc||freeRc) mapperPoisoned.store(true);
    delete t;
    if (release_fence) *release_fence=fence;
    else if (fence>=0) close(fence);
    if (rc) return rc;
    if (freeRc) return freeRc;
    return release_fence?0:-EINVAL;
}
