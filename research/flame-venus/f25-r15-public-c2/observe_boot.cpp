// SPDX-License-Identifier: BSD-3-Clause
// Independent passive early-boot timing observer; no module, property, node
// open, sensor request or service action. No app/user content logging.
#include <sys/system_properties.h>
#include <time.h>
#include <fcntl.h>
#include <unistd.h>
#include <log/log.h>
#include <dirent.h>
#include <errno.h>
#include <cstring>
#include <set>
#include <string>
namespace {
long long now(){timespec t{};if(clock_gettime(CLOCK_BOOTTIME,&t))return -1;return 1000LL*t.tv_sec+t.tv_nsec/1000000;}
std::string prop(const char* k){char b[PROP_VALUE_MAX]={};int n=__system_property_get(k,b);return n>0?std::string(b,n):"<absent>";}
std::string text(const std::string& path){int fd=open(path.c_str(),O_RDONLY|O_CLOEXEC|O_NOFOLLOW);if(fd<0)return "<unavailable>";char b[128];ssize_t n=read(fd,b,sizeof b);close(fd);if(n<=0||n==sizeof b)return "<unavailable>";std::string s(b,n);while(!s.empty()&&(s.back()=='\n'||s.back()=='\r'||s.back()=='\0'))s.pop_back();return s;}
std::string dsps(){
    DIR* d=opendir("/sys/class/remoteproc");if(!d)return "unavailable";
    std::set<std::string> r;bool ok=true;errno=0;
    while(dirent* e=readdir(d)){
        if(std::strncmp(e->d_name,"remoteproc",10)!=0)continue;
        if(r.size()>=8){ok=false;break;}
        const std::string p=std::string("/sys/class/remoteproc/")+e->d_name;
        r.insert(text(p+"/name")+":"+text(p+"/state"));errno=0;
    }
    bool readOk=errno==0;int rc=closedir(d);if(!ok||!readOk||rc)return "unavailable";
    std::string out;for(const auto& s:r){if(!out.empty())out+=",";out+=s;}return out;
}
struct Item{const char* key;std::string last;};
}
int main(){
    constexpr long long kWindow=120000;
    const long long start=now();if(start<0)return 1;
    Item props[]={{"vendor.flame.sensor.registry_ready",{}},{"vendor.flame.sensor.listener_registered",{}},
      {"vendor.flame.sensor.ssc_ready",{}},{"vendor.flame.sensor.suid_observed",{}},
      {"vendor.flame.sensor.first_hal_started",{}},{"vendor.flame.sensor.recovery_attempted",{}},
      {"init.svc.vendor-qti-media-c2-hal-1-0",{}},{"init.svc.vendor.graphics.allocator",{}},
      {"init.svc.media.codec",{}},{"sys.boot_completed",{}}};
    std::string prev;long long completed=-1;
    __android_log_print(ANDROID_LOG_INFO,"FlamePublicTiming","START boot_ms=%lld",start);
    for(;;){
        long long stamp=now();if(stamp<0||stamp-start>=kWindow||(completed>=0&&stamp-completed>=5000))break;
        auto s=dsps();if(s!=prev){__android_log_print(ANDROID_LOG_INFO,"FlamePublicTiming","RP boot_ms=%lld state=%s",stamp,s.c_str());prev=std::move(s);}
        for(auto& p:props){auto v=prop(p.key);
            if(v!=p.last){__android_log_print(ANDROID_LOG_INFO,"FlamePublicTiming","PROP boot_ms=%lld key=%s value=%s",stamp,p.key,v.c_str());p.last=v;}
            if(std::strcmp(p.key,"sys.boot_completed")==0&&v=="1"&&completed<0)completed=stamp;
        }
        timespec t{0,200000000};while(nanosleep(&t,&t)&&errno==EINTR){}
    }
    __android_log_print(ANDROID_LOG_INFO,"FlamePublicTiming","END boot_ms=%lld boot_completed_seen=%d",now(),completed>=0);
    return 0;
}
