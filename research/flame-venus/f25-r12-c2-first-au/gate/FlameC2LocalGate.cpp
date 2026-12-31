// SPDX-License-Identifier: BSD-3-Clause
#include "FlameC2LocalGate.h"
#include "native_receipt.h"
#include <v4l2_codec2/common/FlameVenusVerified.h>
#include <atomic>
#include <cerrno>
#include <cstring>
#include <fcntl.h>
#include <sys/file.h>
#include <sys/stat.h>
#include <sys/sysmacros.h>
#include <sys/utsname.h>
#include <unistd.h>
#include <limits.h>
#include <linux/v4l2-controls.h>
#include <string>
#include <string_view>

#ifndef FLAME_LOCAL_KERNEL_RELEASE
#error exact reviewed R12 kernel.release required
#endif
namespace android::flame_venus {
const char kKernelRelease[]=FLAME_LOCAL_KERNEL_RELEASE;
char kVideoNode[32]={}; // Set only once after reviewed real native gate.
const uint32_t kProfile=V4L2_MPEG_VIDEO_H264_PROFILE_CONSTRAINED_BASELINE;
const uint32_t kLevel=V4L2_MPEG_VIDEO_H264_LEVEL_3_0;
const uint32_t kWidth=320,kHeight=192,kFps=8,kBitrate=0; // local fixture only, no public caps
static std::atomic<bool> gArmed{false};
bool localProofGate(){return gArmed.load(std::memory_order_acquire);}
}
namespace {
using std::string;
constexpr char kNativeMarker[]="/data/local/tmp/flame-venus-v4l2.once";
constexpr char kLocalMarker[]="/data/local/tmp/flame-venus-c2-local.once";
constexpr char kParent[]="/sys/devices/platform/soc/aa00000.video-codec";
constexpr char kProofPath[]="/data/local/tmp/flame-r12-native-c2.proof";
static int gMarkerFd=-1; // Held until dedicated proof process exits.
bool fail(const char* stage){std::fprintf(stderr,"LOCAL_C2_GATE_REFUSED stage=%s errno=%d\n",stage,errno);return false;}
bool readBounded(const char* path,string& out,size_t max,bool rootFile=false){
    int fd=open(path,O_RDONLY|O_CLOEXEC|O_NOFOLLOW);
    if(fd<0)return false;
    struct stat st{};bool ok=true;
    if(rootFile&&(fstat(fd,&st)||!S_ISREG(st.st_mode)||st.st_uid!=0||st.st_nlink!=1||
                  (st.st_mode&07777)!=0600||st.st_size<=0||uint64_t(st.st_size)>max))ok=false;
    out.clear();char buf[4096];
    while(ok){ssize_t n=read(fd,buf,sizeof(buf));if(n<0&&errno==EINTR)continue;
        if(n<0){ok=false;break;}if(!n)break;
        if(size_t(n)>max-out.size()){ok=false;break;}out.append(buf,size_t(n));}
    if(rootFile&&ok&&out.size()!=size_t(st.st_size))ok=false;
    if(close(fd))ok=false;
    return ok&&!out.empty();
}
bool literal(const char* path,const string& expected){string s;if(!readBounded(path,s,8192))return false;while(!s.empty()&&(s.back()=='\n'||s.back()=='\r'||s.back()=='\0'))s.pop_back();return s==expected;}
bool uuid(const char* p){if(!p||std::strlen(p)!=36)return false;for(unsigned i=0;i<36;i++){if(i==8||i==13||i==18||i==23){if(p[i]!='-')return false;}else if(!std::isxdigit(static_cast<unsigned char>(p[i])))return false;}return true;}
bool nodeName(const char* p){if(!p||std::strncmp(p,"/dev/video",10)||std::strlen(p)<11||std::strlen(p)>13||(p[10]=='0'&&p[11]))return false;for(const char*q=p+10;*q;++q)if(*q<'0'||*q>'9')return false;return true;}
bool rootCap(){string s;if(getuid()!=0||geteuid()!=0||!readBounded("/proc/self/status",s,16384))return false;const auto i=s.find("\nCapEff:");if(i==string::npos)return false;char*end=nullptr;errno=0;const char*p=s.c_str()+i+8;const unsigned long long c=std::strtoull(p,&end,16);return end&&end>p&&!errno&&(c&(1ull<<21));}
bool live(const char* boot,const char* release,const char* node,const char* profile){
    using android::flame_venus::kKernelRelease;
    if(!uuid(boot)||!nodeName(node)||!release||std::strcmp(release,kKernelRelease)||!profile||std::strcmp(profile,"456"))return fail("exact_args");
    struct utsname u{};if(uname(&u)||std::strcmp(u.release,kKernelRelease))return fail("kernel_release");
    if(!rootCap()||!literal("/proc/self/attr/current","u:r:su:s0")||!literal("/sys/fs/selinux/enforce","1"))return fail("existing_root_enforcing");
    if(!literal("/proc/sys/kernel/random/boot_id",boot)||!literal("/proc/device-tree/model","Google Pixel 4"))return fail("boot_board");
    if(!literal("/sys/bus/platform/devices/aa00000.video-codec/flame_status",string("HFI_READY_UNVERIFIED_FRAME profile=")+profile)||
       !literal("/sys/module/venus_core/parameters/flame_sm8150_decode","Y")||
       !literal("/sys/module/venus_core/parameters/flame_sm8150_qtbl",profile)||
       !literal("/sys/module/flame_venus_gate/parameters/enumerate","Y")||
       !literal("/sys/module/venus_dec/parameters/flame_android_c2","N"))return fail("real_core_or_root_only_gate");
    struct stat st{};if(lstat("/sys/module/venus_enc",&st)==0||errno!=ENOENT)return fail("encoder_present_or_unknown");
    if(lstat(node,&st)||!S_ISCHR(st.st_mode)||major(st.st_rdev)!=81)return fail("video_node_identity");
    // Construct from numeric basename; exact physical parent required.
    const string cls=string("/sys/class/video4linux/")+(node+5);
    char parent[PATH_MAX];if(!literal((cls+"/name").c_str(),"qcom-venus-decoder")||
       !realpath((cls+"/device").c_str(),parent)||std::strcmp(parent,kParent))return fail("physical_video_parent");
    string marker;if(!readBounded(kNativeMarker,marker,36,true)||marker!=boot)return fail("native_once_marker");
    return true;
}
bool commitLocalMarker(const char*boot){
    bool fresh=true;int fd=open(kLocalMarker,O_CREAT|O_EXCL|O_RDWR|O_NOFOLLOW|O_CLOEXEC,0600);
    if(fd<0&&errno==EEXIST){fresh=false;fd=open(kLocalMarker,O_RDWR|O_NOFOLLOW|O_CLOEXEC);}
    if(fd<0)return fail("local_once_open");
    struct stat st{};
    if(fstat(fd,&st)||!S_ISREG(st.st_mode)||st.st_nlink!=1||st.st_uid!=0||(st.st_mode&07777)!=0600||
       st.st_size>36||flock(fd,LOCK_EX|LOCK_NB)){close(fd);return fail("local_once_identity_or_locked");}
    if(!fresh){char prior[37]={};if(pread(fd,prior,36,0)!=36||!uuid(prior)||!std::strcmp(prior,boot)){close(fd);return fail("local_already_attempted");}}
    if(ftruncate(fd,0)||pwrite(fd,boot,36,0)!=36||fsync(fd)){close(fd);return fail("local_once_commit");}
    gMarkerFd=fd;return true;
}
}
bool flameC2AcceptNativeProof(const char* boot,const char* release,const char* node,const char* profile,const char* proofPath){
    using namespace android::flame_venus;
    if(localProofGate()||gMarkerFd>=0||!proofPath||std::strcmp(proofPath,kProofPath))return fail("local_only_once");
    if(!live(boot,release,node,profile))return false;
    string proof;if(!readBounded(proofPath,proof,512u*1024u,true)||!flame_local::nativeReceipt(proof,boot,release,node,profile))return fail("native_frame_END_receipt");
    if(!commitLocalMarker(boot))return false;
    std::memcpy(kVideoNode,node,std::strlen(node)+1);
    gArmed.store(true,std::memory_order_release);
    std::printf("LOCAL_C2_GATE_ACCEPTED boot_id=%s kernel=%s node=%s profile=%s native_transcript=24 host_END_receipt=verified local_only=true no_global_registration=true\n",boot,release,node,profile);
    return true;
}
bool flameC2PostReleaseReady(const char*boot,const char*release,const char*node,const char*profile){
    if(!android::flame_venus::gArmed.exchange(false,std::memory_order_acq_rel)||gMarkerFd<0)return fail("not_armed");
    return live(boot,release,node,profile);
}
