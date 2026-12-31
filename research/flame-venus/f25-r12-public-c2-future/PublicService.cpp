// SPDX-License-Identifier: BSD-3-Clause
// Source-only public cold-boot service candidate. No system/framework patch.
// A declared instance must register one immutable store, even when hardware
// is unavailable, instead of returning before registration indefinitely.
#define LOG_TAG "FlamePublicCodec2"
#include "PublicEvidenceLock.h"
#include <v4l2_codec2/common/FlameVenusVerified.h>
#include <v4l2_codec2/components/ComponentStore.h>
#include <v4l2_codec2/v4l2/V4L2ComponentStore.h>
#include <codec2/hidl/1.0/ComponentStore.h>
#include <hidl/HidlTransportSupport.h>
#include <C2Config.h>
#include <log/log.h>
#include <minijail.h>
#include <sys/system_properties.h>
#include <sys/utsname.h>
#include <signal.h>
#include <time.h>
#include <unistd.h>
#include <pthread.h>
#include <chrono>
#include <atomic>
#include <string_view>
#include <vector>
#include <condition_variable>
#include <mutex>
#include <memory>
#include <new>
#include <string>
#include <cstring>

namespace {
using Store=std::shared_ptr<C2ComponentStore>;
using android::hardware::media::c2::V1_0::utils::ComponentStore;
constexpr char kInstance[]="flame_venus";
constexpr char kComponent[]="c2.flame.venus.avc.decoder";
constexpr char kDecision[]="vendor.flame.venus.public.decision";
constexpr char kClosed[]="vendor.flame.venus.public.consumer_closed";
constexpr char kPolicy[]="/vendor/etc/seccomp_policy/flame-venus-c2-arm64.policy";
// No query on a Binder thread waits for hardware. Startup decision is finite;
// actual time-to-first-service registration and desktop must be measured.
constexpr long long kStartupBudgetMs=1500;
std::string prop(const char* key){char v[PROP_VALUE_MAX]={};int n=__system_property_get(key,v);return n>0?std::string(v,n):std::string{};}
long long bootMs(){timespec t{};if(clock_gettime(CLOCK_BOOTTIME,&t))return -1;return static_cast<long long>(t.tv_sec)*1000+t.tv_nsec/1000000;}
struct Decision {
    explicit Decision(long long d):deadline(d){}
    const long long deadline;
    std::mutex lock;std::condition_variable cv;
    bool sealed=false,done=false;
    Store store;
    const char* reason="startup_deadline";
};
bool matchingEvidence(){
    utsname u{};
    return android::flame_venus::kVerified&&flame::public_c2::completeEvidence()&&
           uname(&u)==0&&std::strcmp(u.release,android::flame_venus::kKernelRelease)==0&&
           prop("ro.product.vendor.device")=="flame"&&
           (prop("ro.boot.slot_suffix")=="_b"||prop("ro.boot.slot_suffix")=="b")&&geteuid()==1046;
}
void publish(const std::shared_ptr<Decision>& d, Store s, const char* reason) {
    std::lock_guard<std::mutex> g(d->lock);
    if(d->sealed||d->done||bootMs()<0||bootMs()>=d->deadline)return;
    d->store=std::move(s);d->reason=reason;d->done=true;d->cv.notify_all();
}
bool exactInterface(const Store& s) {
    if(!s)return false;
    auto list=s->listComponents();
    if(list.size()!=1||!list[0]||list[0]->name!=kComponent||
       list[0]->kind!=C2Component::KIND_DECODER||list[0]->mediaType!="video/avc")return false;
    std::shared_ptr<C2ComponentInterface> i;
    if(s->createInterface(kComponent,&i)!=C2_OK||!i||i->getName()!=kComponent)return false;
    C2StreamPictureSizeInfo::output size(0u,0u,0u);
    C2StreamProfileLevelInfo::input pl(0u,C2Config::PROFILE_UNUSED,C2Config::LEVEL_UNUSED);
    std::vector<std::unique_ptr<C2Param>> heap;
    return i->query_vb({&size,&pl},{},C2_MAY_BLOCK,&heap)==C2_OK&&
        size.width==android::flame_venus::kWidth&&size.height==android::flame_venus::kHeight&&
        pl.profile==C2Config::PROFILE_AVC_CONSTRAINED_BASELINE&&pl.level==C2Config::LEVEL_AVC_3;
}
void* decide(void* arg) {
    std::unique_ptr<std::shared_ptr<Decision>> owner(static_cast<std::shared_ptr<Decision>*>(arg));
    auto d=*owner;
    if(!matchingEvidence()){publish(d,nullptr,"no_exact_accepted_evidence");return nullptr;}
    while(bootMs()>=0&&bootMs()<d->deadline&&prop(kClosed)=="0") {
        const auto decision=prop(kDecision);
        if(decision=="failed"){publish(d,nullptr,"boot_guard_failed");return nullptr;}
        constexpr std::string_view prefix="ready:";
        if(decision.compare(0,prefix.size(),prefix)==0){
            // Guard has resolved physical sysfs node/strict IOMMU/HFI and
            // exact RO module+firmware bytes. Independently query real ordinary
            // video_device access/caps using existing V4L2Device checks.
            if(!android::flame_venus::armPublicNode(std::string_view(decision).substr(prefix.size()))){
                publish(d,nullptr,"node_receipt_invalid");return nullptr;}
            auto s=android::V4L2ComponentStore::Create();
            if(!exactInterface(s)){publish(d,nullptr,"ordinary_v4l2_or_interface_failed");return nullptr;}
            publish(d,std::move(s),"verified_ordinary_store");return nullptr;
        }
        if(!decision.empty()&&decision!="pending"){publish(d,nullptr,"unknown_boot_decision");return nullptr;}
        // This worker may wait or enter a query-only ioctl; main registration
        // is separately bounded and never joins it after deadline.
        usleep(50000);
    }
    return nullptr;
}
// Log first actual trait call for cold boot timing; do not change its contents.
class LoggedStore final : public ComponentStore {
public:
    explicit LoggedStore(const Store& s):ComponentStore(s){}
    android::hardware::Return<void> listComponents(listComponents_cb cb) override {
        bool old=first_.exchange(false);
        if(old)ALOGI("FLAME_PUBLIC_C2_FIRST_TRAIT_QUERY boot_ms=%lld",bootMs());
        return ComponentStore::listComponents(std::move(cb));
    }
private:
    std::atomic<bool> first_{true};
};
} // namespace
int main(){
    ALOGI("FLAME_PUBLIC_C2_SERVICE_START boot_ms=%lld",bootMs());
    // In a real released candidate the exact ARM64 policy must already be
    // audited/installed. Missing policy is a release blocker, not permission
    // to run an unconfined service.
    if(access(kPolicy,R_OK)!=0){ALOGE("Missing locked seccomp policy");return 1;}
    signal(SIGPIPE,SIG_IGN);
    android::SetUpMinijail(kPolicy,"/vendor/etc/seccomp_policy/flame-venus-c2-arm64-ext.policy");
    android::hardware::configureRpcThreadpool(16,true);
    auto d=std::make_shared<Decision>(bootMs()+kStartupBudgetMs);
    Store chosen;const char* why="no_exact_accepted_evidence";
    if(matchingEvidence()&&prop(kClosed)=="0"&&bootMs()>=0){
        auto* input=new(std::nothrow) std::shared_ptr<Decision>(d);pthread_t tid{};
        if(input&&pthread_create(&tid,nullptr,decide,input)==0){
            // Query-only worker owns its state independently. No detached
            // firmware mutation and no join of uncertain blocking ioctl.
            (void)pthread_detach(tid);
            std::unique_lock<std::mutex> lock(d->lock);
            while(!d->done&&bootMs()>=0&&bootMs()<d->deadline)d->cv.wait_for(lock,std::chrono::milliseconds(25));
            d->sealed=true;chosen=std::move(d->store);why=d->reason;
        }else{delete input;why="startup_worker_creation_failed";}
    }
    // Seal the consumer before any registration, also disallowing another
    // public ready registration on service restart in the same kernel boot.
    // This property's only writer is the ordinary trusted HAL (exact AV).
    if(prop(kClosed)!="0" || __system_property_set(kClosed,"1")!=0 || prop(kClosed)!="1"){
        chosen.reset();why="consumer_already_sealed_or_set_failed";
    }
    // Publication is immutable for this process/boot; no late trait insertion
    // after a framework call_once cache. Empty is explicitly a failed cold
    // hardware boot, NOT a fake component or a successful activation.
    const bool ready=bool(chosen);
    if(!chosen)chosen=std::move(android::ComponentStore::Builder("android.componentStore.flame.empty")).build();
    auto wrapper=android::sp<LoggedStore>::make(chosen);
    if(!wrapper||wrapper->status()!=C2_OK){ALOGE("FLAME_PUBLIC_C2_WRAPPER_FAILED");return 1;}
    if(wrapper->registerAsService(kInstance)!=android::OK){ALOGE("FLAME_PUBLIC_C2_REGISTER_FAILED");return 1;}
    ALOGI("FLAME_PUBLIC_C2_REGISTERED status=%s reason=%s boot_ms=%lld",ready?"READY":"EMPTY_FAILED",why,bootMs());
    android::hardware::joinRpcThreadpool();
    return 0;
}
