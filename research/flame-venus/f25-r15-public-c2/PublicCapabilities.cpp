// SPDX-License-Identifier: BSD-3-Clause
#include "PublicCapabilities.h"
#include <v4l2_codec2/common/FlameVenusVerified.h>
namespace android::flame_venus {
SupportedCapabilities observedAvcCapabilities(){
    SupportedCapabilities c{};c.codec=VideoCodec::H264;
    if(!kVerified||kWidth!=320||kHeight!=192||kFps!=8)return c;
    SupportedProfile sp{};sp.profile=C2Config::PROFILE_AVC_CONSTRAINED_BASELINE;
    sp.min_resolution=sp.max_resolution=ui::Size(320,192);sp.max_framerate_numerator=8;sp.max_framerate_denominator=1;
    c.supportedProfiles={sp};c.defaultProfile=sp.profile;
    c.supportedLevels={C2Config::LEVEL_AVC_3};c.defaultLevel=C2Config::LEVEL_AVC_3;return c;
}
bool matchesObservedAvc(const SupportedCapabilities& c){
    return c.codec==VideoCodec::H264&&c.supportedProfiles.size()==1&&c.supportedLevels.size()==1&&
      c.supportedProfiles[0].profile==C2Config::PROFILE_AVC_CONSTRAINED_BASELINE&&
      c.supportedProfiles[0].min_resolution==ui::Size(320,192)&&c.supportedProfiles[0].max_resolution==ui::Size(320,192)&&
      !c.supportedProfiles[0].encrypted_only&&c.defaultProfile==C2Config::PROFILE_AVC_CONSTRAINED_BASELINE&&
      c.supportedLevels[0]==C2Config::LEVEL_AVC_3&&c.defaultLevel==C2Config::LEVEL_AVC_3;
}
}
