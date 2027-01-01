// SPDX-License-Identifier: BSD-3-Clause
#include "PublicEvidenceLock.h"
#include "PublicRuntimeState.h"
#include <v4l2_codec2/common/FlameVenusVerified.h>
#include <cstring>
#include <algorithm>
#include <mutex>
namespace android::flame_venus {
const bool kVerified=flame::public_c2::completeEvidence();
const char* const kKernelRelease=flame::public_c2::kKernel;
char kVideoNode[32]={};
const uint32_t kProfile=flame::public_c2::kV4L2Profile, kLevel=flame::public_c2::kV4L2Level;
const uint32_t kWidth=flame::public_c2::kWidth, kHeight=flame::public_c2::kHeight;
const uint32_t kFps=flame::public_c2::kFps;
// Initial explicit qualification upper scheduling cap, not a general bitrate claim.
const uint32_t kBitrate=0;
static flame::public_c2::RuntimeState state;
static std::mutex nodeMutex;
bool armPublicNode(std::string_view n) {
    std::lock_guard<std::mutex> lk(nodeMutex);
    if(!kVerified||state.get()!=flame::public_c2::Runtime::Pending||kVideoNode[0]||n.size()<6||n.size()>8||n.substr(0,5)!="video"||
      (n.size()>6&&n[5]=='0')||!std::all_of(n.begin()+5,n.end(),[](char c){return c>='0'&&c<='9';}))return false;
    std::memcpy(kVideoNode,"/dev/",5);std::memcpy(kVideoNode+5,n.data(),n.size());kVideoNode[5+n.size()]='\0';
    return state.beginProbe();
}
bool publicProbeGate(){return kVerified&&state.canProbe();}
bool publicReadyGate(){return kVerified&&state.canCreate();}
bool finishPublicProbe(){return kVerified&&state.ready();}
void invalidatePublic(){state.fail();}
}
