// SPDX-License-Identifier: Apache-2.0
// Engineering AIDL V3 allocator. Only start on a declared engineering image.
#include <aidl/android/hardware/graphics/allocator/BnAllocator.h>
#include <aidl/android/hardware/graphics/allocator/AllocationError.h>
#include <android/binder_manager.h>
#include <android/binder_process.h>
#include <android/binder_stability.h>
#include <dlfcn.h>
#include <fcntl.h>
#include <unistd.h>
#include <sys/stat.h>
#include <sys/sysmacros.h>
#include <memory>
#include <mutex>
#include <cstdio>
#include <cstdlib>
#include <xf86drm.h>
#include <gbm.h>
#include "transport.h"

using namespace aidl::android::hardware::graphics::allocator;
using Status=ndk::ScopedAStatus;
static Status error(AllocationError e) {
    return Status::fromServiceSpecificError(static_cast<int32_t>(e));
}
// Vendor LLNDK functions are absent from public app NDK link libraries.
// Resolve real platform symbols, refusing startup if any are absent.
static decltype(&AIBinder_markVintfStability) mark;
extern "C" void __wrap_AIBinder_markVintfStability(AIBinder *b) {
    if(!mark) std::abort();
    mark(b);
}
class Alloc final : public BnAllocator {
    gbm_device *dev;
    std::mutex lock;
    uint32_t nextId=1;
    bool supports(const BufferDescriptorInfo& d) {
        return d.additionalOptions.empty() &&
            flame::supported(d.width,d.height,d.layerCount,int32_t(d.format),uint64_t(d.usage));
    }
public:
    explicit Alloc(gbm_device *device):dev(device) {}
    Status allocate(const std::vector<uint8_t>&,int32_t,AllocationResult*) override {
        return error(AllocationError::UNSUPPORTED);
    }
    Status isSupported(const BufferDescriptorInfo& d,bool *out) override {
        *out=supports(d);return Status::ok();
    }
    Status getIMapperLibrarySuffix(std::string *out) override {
        *out="flame-test";return Status::ok();
    }
    Status allocate2(const BufferDescriptorInfo& d,int32_t count,AllocationResult *out) override {
        if(!supports(d)) return error(AllocationError::UNSUPPORTED);
        if(count<1||count>16) return error(AllocationError::BAD_DESCRIPTOR);
        std::lock_guard<std::mutex> guard(lock);
        AllocationResult batch;
        uint64_t total=0;
        for(int i=0;i<count;i++){
            uint64_t linear=0;
            std::unique_ptr<gbm_bo,decltype(&gbm_bo_destroy)> bo(
                gbm_bo_create_with_modifiers(dev,d.width,d.height,flame::abgr,&linear,1),gbm_bo_destroy);
            if(!bo) return error(AllocationError::NO_RESOURCES);
            if(gbm_bo_get_modifier(bo.get())||gbm_bo_get_plane_count(bo.get())!=1||
               gbm_bo_get_offset(bo.get(),0)) return error(AllocationError::UNSUPPORTED);
            ndk::ScopedFileDescriptor fd(gbm_bo_get_fd(bo.get()));
            if(fd.get()<0) return error(AllocationError::NO_RESOURCES);
            off_t len=lseek(fd.get(),0,SEEK_END);
            if(len<=0||lseek(fd.get(),0,SEEK_SET)<0||(total+=len)>256ULL*1024*1024)
                return error(AllocationError::NO_RESOURCES);
            cros_gralloc_handle h{};
            if(!flame::pack(h,fd.get(),nextId,d.width,d.height,gbm_bo_get_stride(bo.get()),
                            len,uint64_t(d.usage)))return error(AllocationError::UNSUPPORTED);
            ++nextId;
            if(i && uint32_t(batch.stride)!=h.pixel_stride)return error(AllocationError::NO_RESOURCES);
            batch.stride=h.pixel_stride;
            auto& result=batch.buffers.emplace_back();
            result.fds.emplace_back(std::move(fd));
            result.ints.resize(h.numInts);
            memcpy(result.ints.data(),reinterpret_cast<const char*>(&h)+sizeof(native_handle_t)+sizeof(int),
                   h.numInts*sizeof(int));
        }
        *out=std::move(batch);return Status::ok();
    }
    Status isMultiViewSupported(const std::vector<BufferDescriptorInfo>&,int32_t,bool *out) override {
        *out=false;return Status::ok();
    }
    Status allocateMultiView(const std::vector<BufferDescriptorInfo>&,int32_t,AllocationResult*) override {
        return error(AllocationError::UNSUPPORTED);
    }
};
int main() {
    void *lib=dlopen("libbinder_ndk.so",RTLD_NOW|RTLD_LOCAL);
    if(!lib)return 1;
#define BIND(fn) reinterpret_cast<decltype(&fn)>(dlsym(lib,#fn))
    mark=BIND(AIBinder_markVintfStability);
    auto declared=BIND(AServiceManager_isDeclared);
    auto add=BIND(AServiceManager_addService);
    auto start=BIND(ABinderProcess_startThreadPool);
    auto join=BIND(ABinderProcess_joinThreadPool);
    if(!mark||!declared||!add||!start||!join)return 2;
    std::string name=std::string(IAllocator::descriptor)+"/default";
    if(!declared(name.c_str()))return 3;
    for(int i=128;i<192;i++){
        char path[64];snprintf(path,sizeof(path),"/dev/dri/renderD%d",i);
        ndk::ScopedFileDescriptor fd(open(path,O_RDWR|O_CLOEXEC|O_NOFOLLOW));
        struct stat st{};
        if(fd.get()<0||fstat(fd.get(),&st)||!S_ISCHR(st.st_mode)||major(st.st_rdev)!=226||
           minor(st.st_rdev)!=unsigned(i))continue;
        auto version=drmGetVersion(fd.get());
        if(!version)continue;
        bool msm=version->name && version->name_len==3&&!memcmp(version->name,"msm",3);
        drmFreeVersion(version);
        if(!msm)continue;
        auto dev=gbm_create_device(fd.get());
        if(!dev)continue;
        auto service=ndk::SharedRefBase::make<Alloc>(dev);
        auto binder=service->asBinder();
        if(!binder.get()||add(binder.get(),name.c_str())!=STATUS_OK)return 4;
        start();join();return 5;
    }
    return 6;
}
