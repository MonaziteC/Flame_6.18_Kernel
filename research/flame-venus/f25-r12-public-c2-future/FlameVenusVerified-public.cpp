// SPDX-License-Identifier: BSD-3-Clause
#include "PublicEvidenceLock.h"
#include <v4l2_codec2/common/FlameVenusVerified.h>
#include <cstring>
#include <algorithm>
namespace android::flame_venus {
const bool kVerified=flame::public_c2::completeEvidence();
const char *const kKernelRelease=flame::public_c2::kKernel;
char kVideoNode[32]={};
const uint32_t kProfile=flame::public_c2::kV4L2Profile;
const uint32_t kLevel=flame::public_c2::kV4L2Level;
const uint32_t kWidth=flame::public_c2::kWidth;
const uint32_t kHeight=flame::public_c2::kHeight;
const uint32_t kFps=flame::public_c2::kFps;
// Unproven maximum bitrate must never become an advertised limit.
const uint32_t kBitrate=0;
bool armPublicNode(std::string_view n){
    if(!kVerified||kVideoNode[0]||n.size()<6||n.size()>8||n.substr(0,5)!="video"||
       (n.size()>6&&n[5]=='0')||
       !std::all_of(n.begin()+5,n.end(),[](char c){return c>='0'&&c<='9';}))return false;
    std::memcpy(kVideoNode,"/dev/",5);std::memcpy(kVideoNode+5,n.data(),n.size());
    kVideoNode[5+n.size()]='\0';
    return true;
}
}
