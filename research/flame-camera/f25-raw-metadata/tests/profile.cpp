/* SPDX-License-Identifier: LGPL-2.1-or-later */
/* Synthetic arithmetic fixtures only. Never create an enablement profile. */
#include "flame_raw_profile_generated.h"
#include <cassert>
#include <iostream>
#include <limits>
using namespace flame::raw;
int main() {
    assert(!ready(kProfile)); // stock checkout must remain fail-closed.
    Profile t;
    t.unitCalibrationVerified=true;
    t.pipelineVerified=true;
    t.startOfExposureVerified=true;
    t.rawMinFrameDurationNs=60000000;
    t.rawStallDurationNs=0;
    t.iso100Gain=1.8;
    t.black={64,64,64,64};
    t.white=1023;
    t.greenSplit=1.02f;
    t.illuminants={21,17};
    Matrix matrix{{{1,1},{0,1},{0,1},{0,1},{1,1},{0,1},{0,1},{0,1},{1,1}}};
    for(int i=0;i<2;++i) {
        t.color[i]=matrix;
        t.forward[i]=matrix;
        t.calibration[i]=matrix;
    }
    t.width=3;t.height=2;t.hotPixelMapMeasured=true;t.hotPixels={1,2,3,4};
    t.gains={{{2,1},{1,2}}};
    t.shading[0]=std::vector<float>(24,1.1f);
    t.shading[1]=std::vector<float>(24,2.1f);
    for(unsigned i=0;i<4;++i) t.noise[i]={1e-6*(i+1),1e-6,2e-11,2e-7};
    assert(ready(t));
    assert(sensitivity(t,1)==56 && sensitivity(t,16)==889);
    int32_t previous=0;
    for (unsigned code=0;code<=480;++code) {
        auto iso=sensitivity(t,512.0/(512.0-code));
        assert(iso && *iso>=previous && *iso<=889);
        previous=*iso;
    }
    for (unsigned cfa=0;cfa<4;++cfa) {
       auto n=noiseProfile(t,100,cfa);
       assert(n);
       auto p=channelOrder(cfa);
       for(unsigned i=0;i<4;++i) assert((*n)[2*i]==t.noise[(*p)[i]][0]*100+t.noise[(*p)[i]][1]);
    }
    assert(!channelOrder(4) && !noiseProfile(t,100,4));
    assert(!sensitivity(t,-1) && !sensitivity(t,std::numeric_limits<double>::infinity()));
    auto n=neutral(2,1);
    assert(n && (*n)[0].numerator==500000 && (*n)[1].numerator==1000000);
    assert(!neutral(0,1) && !neutral(1,std::numeric_limits<double>::quiet_NaN()));
    auto a=shadingMap(t,2,1),b=shadingMap(t,1,2),m=shadingMap(t,1,1);
    assert(a&&b&&m&&*a==t.shading[0]&&*b==t.shading[1]);
    for(auto v:*m) assert(std::abs(v-1.6f)<1e-5);
    auto reject=t; reject.unitCalibrationVerified=false; assert(!ready(reject));
    reject=t; reject.pipelineVerified=false; assert(!ready(reject));
    reject=t; reject.startOfExposureVerified=false; assert(!ready(reject));
    reject=t; reject.rawMinFrameDurationNs=0; assert(!ready(reject));
    reject=t; reject.shading[1].pop_back(); assert(!ready(reject));
    reject=t; reject.calibration[1][0].denominator=0; assert(!ready(reject));
    reject=t; reject.white=65535; assert(!ready(reject));
    reject=t; reject.hotPixelMapMeasured=false; assert(!ready(reject));
    reject=t; reject.hotPixels={4032,10}; assert(!ready(reject));
    reject=t; reject.hotPixels={1,2,1,2}; assert(!ready(reject));
    reject=t; reject.shading[1][0]=std::numeric_limits<float>::quiet_NaN(); assert(!ready(reject));
    reject=t; reject.shading[0].assign(24,1); reject.shading[1].assign(24,1); assert(!ready(reject));
    std::cout<<"PASS synthetic profile policy: 481 gain codes, all CFA orders, "
                "neutral/shading math, and closed gates. NOT hardware validation.\n";
}
