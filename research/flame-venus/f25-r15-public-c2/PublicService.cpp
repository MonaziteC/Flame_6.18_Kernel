// SPDX-License-Identifier: BSD-3-Clause
// Public qualification only. Never block Binder registration on a late hardware gate.
#define LOG_TAG "FlamePublicCodec2"
#include "PublicEvidenceLock.h"
#include "PublicCapabilities.h"
#include <v4l2_codec2/common/FlameVenusVerified.h>
#include <v4l2_codec2/components/ComponentStore.h>
#include <v4l2_codec2/v4l2/V4L2ComponentFactory.h>
#include <v4l2_codec2/v4l2/V4L2ComponentCommon.h>
#include <v4l2_codec2/v4l2/V4L2Device.h>
#include <codec2/hidl/1.0/ComponentStore.h>
#include <hidl/HidlTransportSupport.h>
#include <log/log.h>
#include <minijail.h>
#include <sys/system_properties.h>
#include <sys/utsname.h>
#include <signal.h>
#include <time.h>
#include <unistd.h>
#include <fcntl.h>
#include <cerrno>
#include <pthread.h>
#include <atomic>
#include <string>
#include <cstring>
#include <algorithm>
#include <vector>
namespace {
using Store=std::shared_ptr<C2ComponentStore>;
using android::hardware::media::c2::V1_0::utils::ComponentStore;
namespace fv=android::flame_venus;
constexpr char kInstance[]="flame_venus",kComponent[]="c2.flame.venus.avc.decoder";
constexpr char kDecision[]="vendor.flame.venus.public.decision",kEnable[]="vendor.flame.venus.public.enable";
constexpr char kPolicy[]="/vendor/etc/seccomp_policy/flame-venus-c2-arm64.policy";
constexpr char kExtPolicy[]="/vendor/etc/seccomp_policy/flame-venus-c2-arm64-ext.policy";
// The registered service may wait inert for Airbrush or the user to finish.
// No deadline starts merely because class hal registered. Once the explicit
// qualification enable is observed, its one-shot deadline never resets.
constexpr long long kPostEnableBudgetMs=90000;
std::atomic<long long> activeDeadline{0};
std::atomic<bool> finished{false};
std::string prop(const char* key){char v[PROP_VALUE_MAX]={};int n=__system_property_get(key,v);return n>0?std::string(v,n):std::string{};}
long long bootMs(){timespec t{};if(clock_gettime(CLOCK_BOOTTIME,&t))return -1;return static_cast<long long>(t.tv_sec)*1000+t.tv_nsec/1000000;}
// A host decision is valid only for the process it actually observed.
// The property may outlive a same-boot service crash; PID alone is insufficient.
std::string serviceStartToken(){
    int fd=open("/proc/self/stat",O_RDONLY|O_CLOEXEC|O_NOFOLLOW);if(fd<0)return {};
    char buf[4096];ssize_t n;
    do{n=read(fd,buf,sizeof buf);}while(n<0&&errno==EINTR);
    const int rc=close(fd);if(n<=0||n>=ssize_t(sizeof buf)||rc)return {};
    const std::string s(buf,n);auto pos=s.rfind(") ");if(pos==std::string::npos)return {};
    pos+=2;
    // The first token after the bracket is /proc/PID/stat field 3.
    for(unsigned f=3;f<22;++f){const auto end=s.find(' ',pos);if(end==std::string::npos||end==pos)return {};pos=end+1;}
    const auto end=s.find(' ',pos);if(end==std::string::npos||end==pos||end-pos>20)return {};
    const auto ticks=s.substr(pos,end-pos);
    if(ticks[0]=='0'||!std::all_of(ticks.begin(),ticks.end(),[](char c){return c>='0'&&c<='9';}))return {};
    const auto pid=getpid();if(pid<=0)return {};
    return std::to_string(pid)+":"+ticks;
}
bool readyDecisionNode(const std::string& decision,const std::string& token,std::string_view& node){
    if(token.empty()||decision.rfind("ready:",0)!=0)return false;
    const std::string suffix=":"+token;
    if(decision.size()<=6+suffix.size()||!decision.ends_with(suffix))return false;
    node=std::string_view(decision).substr(6,decision.size()-6-suffix.size());
    // armPublicNode independently validates canonical video number.
    return node.find(':')==std::string_view::npos;
}
std::string selfToken;
bool matchingEvidence(){utsname u{};return fv::kVerified&&flame::public_c2::completeEvidence()&&uname(&u)==0&&!strcmp(u.release,fv::kKernelRelease)&&prop("ro.product.vendor.device")=="flame"&&(prop("ro.boot.slot_suffix")=="_b"||prop("ro.boot.slot_suffix")=="b")&&geteuid()==1046;}
void terminal(const char* why){if(finished.exchange(true))return;fv::invalidatePublic();ALOGE("FLAME_PUBLIC_C2_FAILED reason=%s boot_ms=%lld",why,bootMs());}
void* deadlineWatch(void*) {
    // Query-only worker may block on a vendor ioctl. This independent watchdog
    // seals failed readiness, without killing/unloading any firmware actor.
    while(!finished.load(std::memory_order_acquire)){
        const auto end=activeDeadline.load(std::memory_order_acquire),now=bootMs();
        if(end<=0||now<0||now>=end||prop(kEnable)!="1") {terminal("post_enable_deadline_or_withdrawn");return nullptr;}
        usleep(50000);
    }
    return nullptr;
}
void* lateProbe(void*){
    while(!finished.load(std::memory_order_acquire)){
        if(!matchingEvidence()){terminal("identity_mismatch");return nullptr;}
        const auto enable=prop(kEnable),decision=prop(kDecision);auto deadline=activeDeadline.load(std::memory_order_acquire);
        if((enable.empty()||enable=="0")&&deadline==0&&(decision.empty()||decision=="pending")){
            // Intentional inert wait: no V4L2 open, gate stage or property writes.
            usleep(500000);continue;
        }
        if(enable!="1"||prop("sys.boot_completed")!="1"){terminal("explicit_late_optin_missing_or_withdrawn");return nullptr;}
        if(deadline==0){
            const auto now=bootMs();if(now<0){terminal("clock");return nullptr;}
            deadline=now+kPostEnableBudgetMs;activeDeadline.store(deadline,std::memory_order_release);
            pthread_t timer{};if(pthread_create(&timer,nullptr,deadlineWatch,nullptr)!=0){terminal("deadline_worker_create");return nullptr;}
            (void)pthread_detach(timer);
        }
        if(bootMs()<0||bootMs()>=deadline||decision=="failed"){terminal("late_guard_failed_or_timeout");return nullptr;}
        if(decision.rfind("ready:",0)==0){
            std::string_view node;
            if(!readyDecisionNode(decision,selfToken,node)||serviceStartToken()!=selfToken||!fv::armPublicNode(node)){terminal("late_node_or_process_identity");return nullptr;}
            const auto caps=android::V4L2Device::queryDecodingCapabilities(android::VideoCodec::H264);
            if(finished.load()||bootMs()<0||bootMs()>=deadline||!matchingEvidence()||prop(kEnable)!="1"||prop(kDecision)!=decision||serviceStartToken()!=selfToken||prop("sys.boot_completed")!="1"||!fv::matchesObservedAvc(caps)){terminal("ordinary_query_failed");return nullptr;}
            if(finished.exchange(true)||!fv::finishPublicProbe()){fv::invalidatePublic();ALOGE("FLAME_PUBLIC_C2_FAILED reason=readiness_race");return nullptr;}
            ALOGI("FLAME_PUBLIC_C2_READY boot_ms=%lld process=%s",bootMs(),selfToken.c_str());
            // Do not kill or reset active sessions. Failure closes future creates
            // and future starts; the host still monitors Android epoch and SSC.
            for(;;){
                if(prop(kEnable)!="1"||prop(kDecision)!=decision||prop("sys.boot_completed")!="1"||serviceStartToken()!=selfToken){
                    fv::invalidatePublic();ALOGE("FLAME_PUBLIC_C2_REVOKED reason=host_decision_or_epoch boot_ms=%lld",bootMs());return nullptr;
                }
                usleep(500000);
            }
        }
        if(decision!="pending"&&!decision.empty()){terminal("unknown_decision");return nullptr;}
        usleep(100000);
    }
    return nullptr;
}
Store buildStaticStore(bool approved){
    auto b=android::ComponentStore::Builder(approved?"android.componentStore.flame_venus":"android.componentStore.flame.empty");
    if(approved)b.decoder(android::V4L2ComponentName::kH264Decoder,android::VideoCodec::H264,&android::V4L2ComponentFactory::create);
    return std::move(b).build();
}
bool exactMetadata(const Store& s){
    auto list=s->listComponents();if(list.size()!=1||!list[0]||list[0]->name!=kComponent||list[0]->kind!=C2Component::KIND_DECODER||list[0]->mediaType!="video/avc")return false;
    std::shared_ptr<C2ComponentInterface> i;
    if(s->createInterface(kComponent,&i)!=C2_OK||!i||i->getName()!=kComponent)return false;
    C2StreamPictureSizeInfo::output size(0u,0u,0u);
    C2StreamProfileLevelInfo::input pl(0u,C2Config::PROFILE_UNUSED,C2Config::LEVEL_UNUSED);
    std::vector<std::unique_ptr<C2Param>> heap;
    return i->query_vb({&size,&pl},{},C2_DONT_BLOCK,&heap)==C2_OK&&size.width==320&&size.height==192&&pl.profile==C2Config::PROFILE_AVC_CONSTRAINED_BASELINE&&pl.level==C2Config::LEVEL_AVC_3;
}
class LoggedStore final:public ComponentStore {
public:explicit LoggedStore(const Store& s):ComponentStore(s){}
    android::hardware::Return<void> listComponents(listComponents_cb cb) override {
        if(first_.exchange(false))ALOGI("FLAME_PUBLIC_C2_FIRST_TRAIT_QUERY boot_ms=%lld ready=%u",bootMs(),unsigned(fv::publicReadyGate()));
        return ComponentStore::listComponents(std::move(cb));
    }
private:std::atomic<bool> first_{true};
};
}
int main(){
    ALOGI("FLAME_PUBLIC_C2_SERVICE_START boot_ms=%lld",bootMs());
    if(access(kPolicy,R_OK)!=0||access(kExtPolicy,R_OK)!=0){ALOGE("Missing locked base or extension seccomp policy");return 1;}
    signal(SIGPIPE,SIG_IGN);android::SetUpMinijail(kPolicy,kExtPolicy);
    android::hardware::configureRpcThreadpool(8,true);
    selfToken=serviceStartToken();
    bool approved=matchingEvidence()&&!selfToken.empty();auto chosen=buildStaticStore(approved);
    if(approved&&!exactMetadata(chosen)){approved=false;chosen=buildStaticStore(false);terminal("static_metadata_contract");}
    auto wrapper=android::sp<LoggedStore>::make(chosen);
    if(!wrapper||wrapper->status()!=C2_OK||wrapper->registerAsService(kInstance)!=android::OK){ALOGE("FLAME_PUBLIC_C2_REGISTER_FAILED");return 1;}
    ALOGI("FLAME_PUBLIC_C2_REGISTERED status=%s boot_ms=%lld process=%s",approved?"STATIC_NARROW_PENDING":"EMPTY_NOT_AUTHORIZED",bootMs(),selfToken.c_str());
    if(approved){
        pthread_t tid{};if(pthread_create(&tid,nullptr,lateProbe,nullptr)!=0)terminal("worker_create");else (void)pthread_detach(tid);
    }else fv::invalidatePublic();
    android::hardware::joinRpcThreadpool();return 0;
}
