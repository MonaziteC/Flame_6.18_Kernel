// SPDX-License-Identifier: GPL-2.0-only
#include <aidl/android/hardware/graphics/composer3/BnComposer.h>
#include <aidl/android/hardware/graphics/composer3/BnComposerClient.h>
#include <aidl/android/hardware/graphics/composer3/IComposerCallback.h>
#include <thread>
#include <map>
#include <condition_variable>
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

#include "transport.h"
extern "C" int flame_open();
extern "C" int flame_present(int,uint32_t,int);
using namespace aidl::android::hardware::graphics::composer3;
namespace common=aidl::android::hardware::graphics::common;
using Status=ndk::ScopedAStatus;
static Status fail(int e){return Status::fromServiceSpecificError(e);}
static decltype(&AIBinder_markVintfStability) mark;
extern "C" void __wrap_AIBinder_markVintfStability(AIBinder *b) {
    if(!mark) std::abort();
    mark(b);
}

struct Slot {
    ndk::ScopedFileDescriptor fd;
    uint32_t pitch=0;
};
class Client final: public BnComposerClient {
    static constexpr int period=16666667;
    std::mutex mu;
    std::condition_variable wake;
    bool done=false,vsync=false,powered=true,validated=false;
    std::shared_ptr<IComposerCallback> callback;
    std::map<int64_t,Composition> layers;
    int64_t serial=0;
    std::vector<Slot> slots;
    int slot=-1;
    ndk::ScopedFileDescriptor acquire;
    std::thread timer;
    void ticks(){
        using namespace std::chrono;
        std::unique_lock guard(mu);
        while(!done){
            wake.wait(guard,[&]{return done||(vsync&&powered&&callback);});
            if(done)break;
            if(wake.wait_for(guard,nanoseconds(period))!=std::cv_status::timeout)continue;
            auto cb=callback;
            guard.unlock();
            auto now=duration_cast<nanoseconds>(steady_clock::now().time_since_epoch()).count();
            (void)cb->onVsync(0,now,period);
            guard.lock();
        }
    }
    int target(const Buffer& b){
        if(b.slot<0||size_t(b.slot)>=slots.size())return 4;
        auto& s=slots[b.slot];
        if(b.handle){
            cros_gralloc_handle h{};
            auto& n=*b.handle;
            if(n.fds.size()!=1||n.ints.size()!=(sizeof(h)-sizeof(native_handle_t))/4-1)return 4;
            memcpy(reinterpret_cast<char*>(&h)+sizeof(native_handle_t)+4,n.ints.data(),n.ints.size()*4);
            struct stat st{};
            int fd=n.fds[0].get();
            if(fstat(fd,&st)||h.magic!=0xABCDDCBA||h.format!=flame::abgr||h.droid_format!=1||
               h.num_planes!=1||h.width!=1080||h.height!=2280||h.format_modifier||h.tiling||
               h.offsets[0]||h.reserved_region_size||(h.use_flags&256)||!h.id||
               !flame::supported(1080,2280,1,1,h.usage)||h.pixel_stride<1080||h.pixel_stride>16384||
               h.strides[0]!=4*h.pixel_stride||h.sizes[0]<2280*h.strides[0]||
               h.total_size!=h.sizes[0]||st.st_size!=int64_t(h.total_size))return 4;
            int copy=fcntl(fd,F_DUPFD_CLOEXEC,0);
            if(copy<0)return 6;
            s.fd.set(copy);s.pitch=h.strides[0];
        }
        if(s.fd.get()<0)return 4;
        acquire.set(b.fence.get()>=0?fcntl(b.fence.get(),F_DUPFD_CLOEXEC,0):-1);
        if(b.fence.get()>=0&&acquire.get()<0)return 6;
        slot=b.slot;return 0;
    }
    using R=CommandResultPayload;
    int command(const DisplayCommand& c,std::vector<R>* out){
        if(c.display)return 2;
        for(auto& l:c.layers){
            auto it=layers.find(l.layer);
            if(it==layers.end())return 3;
            if(l.sidebandStream)return 8;
            if(l.composition){it->second=l.composition->composition;validated=false;}
        }
        if(c.clientTarget){int e=target(c.clientTarget->buffer);if(e)return e;}
        if(c.validateDisplay||c.presentOrValidateDisplay){
            ChangedCompositionTypes changes{};
            for(auto& [id,type]:layers)if(type!=Composition::CLIENT){
                auto& l=changes.layers.emplace_back();l.layer=id;l.composition=Composition::CLIENT;
            }
            validated=changes.layers.empty();
            if(!validated)out->push_back(R::make<R::changedCompositionTypes>(std::move(changes)));
            if(c.presentOrValidateDisplay){
                PresentOrValidate v{};v.result=PresentOrValidate::Result::Validated;
                out->push_back(R::make<R::presentOrValidateResult>(std::move(v)));
            }
        }
        if(c.acceptDisplayChanges){for(auto& entry:layers)entry.second=Composition::CLIENT;validated=true;}
        if(c.presentDisplay){
            if(!validated)return 7;
            if(!powered||slot<0||size_t(slot)>=slots.size())return 4;
            auto& s=slots[slot];
            int f=flame_present(s.fd.get(),s.pitch,acquire.get());
            if(f<0)return 6;
            acquire.set(-1);
            PresentFence pf{};pf.fence.set(f);
            out->push_back(R::make<R::presentFence>(std::move(pf)));
        }
        return 0;
    }
    Status execute(const std::vector<DisplayCommand>& cmds,std::vector<R>* out){
        for(size_t i=0;i<cmds.size();i++){
            int e=command(cmds[i],out);
            if(e){CommandError err{};err.commandIndex=i;err.errorCode=e;
                out->push_back(R::make<R::error>(std::move(err)));}
        }
        return Status::ok();
    }
public:
    Client():timer([this]{ticks();}){}
    ~Client() override{
        {std::lock_guard guard(mu);done=true;wake.notify_all();}
        timer.join();
    }
#include "methods.inc"
};
class Composer final: public BnComposer {
    std::mutex mu;
    std::weak_ptr<Client> client;
public:
    Status getCapabilities(std::vector<Capability>* out) override{out->clear();return Status::ok();}
    Status createClient(std::shared_ptr<IComposerClient>* out) override{
        std::lock_guard guard(mu);
        if(!client.expired())return fail(6);
        auto c=ndk::SharedRefBase::make<Client>();client=c;*out=c;
        return Status::ok();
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
    std::string name=std::string(IComposer::descriptor)+"/default";
    if(!declared(name.c_str()))return 3;

    if(flame_open())return 6;
    auto service=ndk::SharedRefBase::make<Composer>();
    auto binder=service->asBinder();
    if(!binder.get()||add(binder.get(),name.c_str())!=STATUS_OK)return 4;
    start();join();return 5;
}
