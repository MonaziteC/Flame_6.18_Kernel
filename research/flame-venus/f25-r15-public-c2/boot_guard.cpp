// SPDX-License-Identifier: BSD-3-Clause
// Read-only dedicated boot observer. It NEVER loads, unloads or resets a
// module itself; existing init vendor_modprobe services perform exact stages.
#include "ColdBootState.h"
#include "PublicEvidenceLock.h"
#include "Sha256.h"
#include <sys/system_properties.h>
#include <sys/utsname.h>
#include <sys/stat.h>
#include <sys/sysmacros.h>
#include <time.h>
#include <fcntl.h>
#include <unistd.h>
#include <dirent.h>
#include <limits.h>
#include <errno.h>
#include <cstdio>
#include <log/log.h>
#include <cstring>
#include <string>
#include <string_view>
#include <set>
#include <array>
#include <algorithm>

namespace {
using flame::public_c2::Snapshot;
namespace pub=flame::public_c2;
constexpr char kDecision[]="vendor.flame.venus.public.decision";
constexpr char kStage[]="vendor.flame.venus.public.stage";
constexpr char kClosed[]="vendor.flame.venus.public.consumer_closed";
constexpr char kEnable[]="vendor.flame.venus.public.enable";
constexpr char kParent[]="/sys/devices/platform/soc/aa00000.video-codec";
constexpr char kDevice[]="/sys/bus/platform/devices/aa00000.video-codec";
constexpr char kBoot[]="/proc/sys/kernel/random/boot_id";
constexpr char kDt[]="/proc/device-tree/soc@0/video-codec@aa00000/status";
std::string property(const char* key){char v[PROP_VALUE_MAX]={};int n=__system_property_get(key,v);return n>0?std::string(v,n):std::string{};}
bool put(const char* k,const char* v){return __system_property_set(k,v)==0&&property(k)==v;}
bool readText(const std::string& path,std::string& out,size_t max=8192){
    int fd=open(path.c_str(),O_RDONLY|O_CLOEXEC|O_NOFOLLOW);if(fd<0)return false;
    out.clear();char b[1024];bool ok=true;
    for(;;){ssize_t n=read(fd,b,sizeof b);if(n<0&&errno==EINTR)continue;if(n<0){ok=false;break;}if(!n)break;
        if(size_t(n)>max-out.size()){ok=false;break;}out.append(b,n);}
    if(close(fd))ok=false;
    while(!out.empty()&&(out.back()=='\n'||out.back()=='\r'||out.back()=='\0'))out.pop_back();
    return ok&&!out.empty()&&out.find('\0')==std::string::npos;
}
bool value(const std::string& path,std::string_view expected){std::string s;return readText(path,s)&&s==expected;}
bool absent(const std::string& path){struct stat st{};return lstat(path.c_str(),&st)!=0&&errno==ENOENT;}
bool presentDir(const std::string& path){struct stat st{};return stat(path.c_str(),&st)==0&&S_ISDIR(st.st_mode);}
std::string real(const std::string& path){char b[PATH_MAX];return realpath(path.c_str(),b)?b:"";}
std::set<std::string> names(const std::string& path,bool& ok){
    ok=false;std::set<std::string> out;DIR* d=opendir(path.c_str());if(!d)return out;
    errno=0;while(dirent* e=readdir(d)){std::string n=e->d_name;if(n=="."||n=="..")continue;
        if(out.size()>=128){closedir(d);return {};}out.insert(n);errno=0;}
    const bool readOk=errno==0;const int closeRc=closedir(d);ok=readOk&&closeRc==0;return out;
}
bool allDSPs(){
    bool ok=false;auto ns=names("/sys/class/remoteproc",ok);if(!ok||ns.size()!=4)return false;
    std::set<std::string> rp;
    for(const auto& n:ns){std::string path="/sys/class/remoteproc/"+n,name;
        if(!readText(path+"/name",name,128)||!value(path+"/state","running")||!rp.insert(name).second)return false;}
    return rp==std::set<std::string>{"adsp","cdsp","modem","slpi"};
}
bool digest(const pub::FilePin& p){
    int fd=open(p.path,O_RDONLY|O_CLOEXEC|O_NOFOLLOW);if(fd<0)return false;
    struct stat st{};bool ok=fstat(fd,&st)==0&&S_ISREG(st.st_mode)&&st.st_size>0&&st.st_size<=64*1024*1024;
    pub::Sha256 ctx;unsigned char out[32];unsigned char b[16384];uint64_t total=0;
    while(ok){ssize_t n=read(fd,b,sizeof b);if(n<0&&errno==EINTR)continue;if(n<0){ok=false;break;}if(!n)break;
        total+=n;if(total>uint64_t(st.st_size)){ok=false;break;}ctx.update(b,n);}
    if(close(fd))ok=false;
    if(!ok||total!=uint64_t(st.st_size))return false;
    ctx.finish(out);
    char h[65];for(unsigned i=0;i<32;i++)std::snprintf(h+2*i,3,"%02x",out[i]);return std::strcmp(h,p.sha256)==0;
}
bool strictGroup(){
    std::string g=real(std::string(kDevice)+"/iommu_group");
    constexpr std::string_view prefix="/sys/kernel/iommu_groups/";
    if(g.compare(0,prefix.size(),prefix)!=0||g.size()==prefix.size()||
       !std::all_of(g.begin()+prefix.size(),g.end(),[](char c){return c>='0'&&c<='9';})||!value(g+"/type","DMA"))return false;
    bool ok=false;if(names(g+"/devices",ok)!=std::set<std::string>{"aa00000.video-codec"}||!ok)return false;
    std::string r;if(!readText(g+"/reserved_regions",r))return false;
    bool lo=false,hi=false;size_t off=0;
    while(off<r.size()){
        size_t end=r.find('\n',off);if(end==std::string::npos)end=r.size();std::string l=r.substr(off,end-off);
        unsigned long long a=0,b=0;char t[32]={},extra=0;
        if(std::sscanf(l.c_str(),"%llx %llx %31s %c",&a,&b,t,&extra)==3&&std::strcmp(t,"reserved")==0){
          lo|=a==0&&b==0x257fffff;hi|=a==0xe0000000&&b==0xffffffff;
        }
        off=end+1;
    }
    return lo&&hi;
}
bool nodeName(const std::string& n){return n.size()>=6&&n.size()<=8&&n.compare(0,5,"video")==0&&!(n.size()>6&&n[5]=='0')&&std::all_of(n.begin()+5,n.end(),[](char c){return c>='0'&&c<='9';});}
std::string uniqueNode(){
    bool ok=false;auto ns=names("/sys/class/video4linux",ok);if(!ok)return {};
    std::string node;
    for(const auto& n:ns){
        if(!nodeName(n))continue;
        std::string cls="/sys/class/video4linux/"+n;
        // Inspect sysfs only; never open unrelated video nodes.
        if(!value(cls+"/name","qcom-venus-decoder")||real(cls+"/device")!=kParent)continue;
        struct stat st{};std::string path="/dev/"+n;
        if(lstat(path.c_str(),&st)||!S_ISCHR(st.st_mode)||major(st.st_rdev)!=81||!node.empty())return {};
        node=n;
    }
    return node;
}
int64_t nowMs(){timespec ts{};if(clock_gettime(CLOCK_BOOTTIME,&ts)||ts.tv_sec<0||ts.tv_sec>(INT64_MAX-999)/1000)return -1;return int64_t(ts.tv_sec)*1000+ts.tv_nsec/1000000;}
bool sameIdentity(const std::string& boot){utsname u{};return !boot.empty()&&value(kBoot,boot)&&
    uname(&u)==0&&std::strcmp(u.release,pub::kKernel)==0&&property("ro.product.vendor.device")=="flame"&&
    (property("ro.boot.slot_suffix")=="_b"||property("ro.boot.slot_suffix")=="b")&&value("/sys/fs/selinux/enforce","1");}
void terminalFailure(const char* why){
    __android_log_print(ANDROID_LOG_ERROR,"FlamePublicVenus","BOOT_FAILED stage=%s boot_ms=%lld",why,static_cast<long long>(nowMs()));
    // Never promote a decision after a timeout/failure, even if a module later completes.
    if(property(kDecision)=="pending")put(kDecision,"failed");
}
Snapshot observe(const std::string& boot,std::string& node,pub::Phase phase){
    Snapshot s; s.sameBoot=sameIdentity(boot);
    // Scene state is independent of display brightness/user apps.
    s.safeBase=s.sameBoot;
    s.gateModule=presentDir("/sys/module/flame_venus_gate");
    s.coreModule=presentDir("/sys/module/venus_core");
    s.decoderModule=presentDir("/sys/module/venus_dec");
    s.encoderModule=presentDir("/sys/module/venus_enc");
    if(phase==pub::Phase::Prerequisites)
        s.safeBase=s.safeBase&&value(kDt,"disabled")&&absent(kDevice)&&absent("/sys/bus/platform/drivers/qcom-venus");
    s.prereqReady=property("sys.boot_completed")=="1"&&property(kEnable)=="1"&&allDSPs()&&property("vendor.flame.sensor.registry_ready")=="1"&&property("vendor.flame.sensor.first_hal_started")=="1"&&property("vendor.flame.sensor.ssc_ready")=="1"&&
        property("vendor.flame.sensor.listener_registered")=="1"&&
        property("vendor.flame.sensor.recovery_attempted")=="0"&&property("vendor.flame.sensor.suid_observed")=="ready:r=ok,a=ok,g=ok";
    if(s.gateModule){
        s.gateFailed=value("/sys/module/flame_venus_gate/parameters/result","GFAIL_STOP");
        s.gateReady=value("/sys/module/flame_venus_gate/parameters/result","GREADY")&&value(kDt,"okay");
        s.strictExclusive=s.gateReady&&strictGroup();
        s.unbound=absent(std::string(kDevice)+"/driver");
    }
    if(s.coreModule){
        std::string state;
        if(readText(std::string(kDevice)+"/flame_status",state)){
            s.hfiReady=state=="HFI_READY_UNVERIFIED_FRAME profile=456"&&real(std::string(kDevice)+"/driver").ends_with("/qcom-venus")&&
                value("/sys/module/venus_core/parameters/flame_sm8150_decode","Y")&&value("/sys/module/venus_core/parameters/flame_sm8150_qtbl","456");
            s.coreFailed=state.find("FAILED")!=std::string::npos||state.find("QUARANTINED")!=std::string::npos;
        }
    }
    if(s.decoderModule){s.publicAccess=value("/sys/module/venus_dec/parameters/flame_android_c2","Y");node=uniqueNode();s.uniquePhysicalDecoder=!node.empty();}
    return s;
}
} // namespace
int main(){
    if(property(kDecision)!="pending"||property(kClosed)!="0"||property(kEnable)!="1"||property("sys.boot_completed")!="1")return 2; // init owns one per-boot initial pending decision
    if(!pub::completeEvidence()){terminalFailure("no_accepted_evidence");return 3;}
    std::string boot;if(!readText(kBoot,boot,64)||!sameIdentity(boot)){terminalFailure("identity");return 4;}
    int64_t begin=nowMs();pub::ColdBootState state(begin);
    __android_log_print(ANDROID_LOG_INFO,"FlamePublicVenus","MONITOR_START boot_ms=%lld",static_cast<long long>(begin));
    // Exact immutable vendor bytes before the first privileged init request.
    for(const auto& p:pub::kModules)if(!digest(p)){terminalFailure("module_hash");return 5;}
    for(const auto& p:pub::kFirmware)if(!digest(p)){terminalFailure("firmware_hash");return 5;}
    for(;;){
        if(property(kDecision)!="pending")return 6;
        if(property(kEnable)!="1"){terminalFailure("enable_withdrawn");return 6;}
        if(property(kClosed)!="0"){terminalFailure("consumer_sealed");return 6;}
        std::string node;const auto snapshot=observe(boot,node,state.phase());
        auto action=state.step(nowMs(),snapshot);
        const char* requested=nullptr;
        switch(action){
        case pub::Action::None:break;
        case pub::Action::RequestGate:requested="gate";break;
        case pub::Action::RequestCore:requested="core";break;
        case pub::Action::RequestDecoder:requested="decoder";break;
        case pub::Action::PublishFailed:terminalFailure("actual_gate_or_timeout");return 7;
        case pub::Action::PublishReady:{
            if(!sameIdentity(boot)||node.empty()||property(kDecision)!="pending"||property(kClosed)!="0"||property(kEnable)!="1"){
                terminalFailure("final_identity");return 8;}
            std::string v="ready:"+node;
            if(!put(kDecision,v.c_str())){terminalFailure("decision_property");return 9;}
            __android_log_print(ANDROID_LOG_INFO,"FlamePublicVenus","BOOT_READY node=%s profile=456 boot_ms=%lld",node.c_str(),static_cast<long long>(nowMs()));return 0;
        }}
        if(requested){
            if(property(kClosed)!="0"){terminalFailure("consumer_sealed");return 6;}
            if(!put(kStage,requested)){terminalFailure("stage_property");return 10;}
            __android_log_print(ANDROID_LOG_INFO,"FlamePublicVenus","STAGE requested=%s boot_ms=%lld",requested,static_cast<long long>(nowMs()));
        }
        timespec delay{0,100000000};while(nanosleep(&delay,&delay)&&errno==EINTR){}
    }
}
