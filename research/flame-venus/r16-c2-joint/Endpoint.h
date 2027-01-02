// SPDX-License-Identifier: BSD-3-Clause
#pragma once
#include <string_view>
namespace android::flame_encoder {
// Host pairs sysfs videoN/dev with stat(/dev/videoN) and the encoder driver.
// CONFIG_VIDEO_FIXED_MINOR_RANGES=n means N need not equal the minor.
inline int endpointMinor(std::string_view s) {
    auto number=[](std::string_view v) -> int {
        if(v.empty()||v.size()>3||(v.size()>1&&v.front()=='0'))return -1;
        int n=0;
        for(char c:v){if(c<'0'||c>'9')return -1;n=n*10+(c-'0');}
        return n<=255?n:-1;
    };
    if(!s.starts_with("/dev/video"))return -1;
    s.remove_prefix(10);
    const auto pos=s.find(':');
    if(pos==s.npos||number(s.substr(0,pos))<0)return -1;
    return number(s.substr(pos+1));
}
}
