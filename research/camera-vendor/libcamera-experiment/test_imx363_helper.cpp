// SPDX-License-Identifier: LGPL-2.1-or-later
#include <cassert>
#include <cmath>
#include <cstdlib>
#include <cstdio>
#include "camera_sensor_helper.h"
#include "libcamera/internal/camera_sensor_properties.h"
using namespace libcamera;
int main()
{
    auto helper = ipa::CameraSensorHelperFactoryBase::create("imx363");
    assert(helper && helper->blackLevel().value_or(-1) == 4096);
    unsigned int maxCodeError = 0;
    for (unsigned int code=0; code<=480; ++code) {
        double gain=helper->gain(code);
        assert(std::abs(gain-512.0/(512-code)) < 1e-10);
        unsigned int recovered=helper->gainCode(gain);
        unsigned int err=recovered>code?recovered-code:code-recovered;
        assert(err<=1);
        if(err>maxCodeError) maxCodeError=err;
    }
    assert(helper->gain(0)==1.0 && helper->gain(480)==16.0);
    const auto *props=CameraSensorProperties::get("imx363");
    assert(props && props->unitCellSize.width==1400 && props->unitCellSize.height==1400);
    using namespace controls::draft;
    assert(props->testPatternModes.size()==5);
    assert(props->testPatternModes.at(TestPatternModeOff)==0);
    assert(props->testPatternModes.at(TestPatternModeSolidColor)==1);
    assert(props->testPatternModes.at(TestPatternModeColorBars)==2);
    assert(props->testPatternModes.at(TestPatternModeColorBarsFadeToGray)==3);
    assert(props->testPatternModes.at(TestPatternModePn9)==4);
    assert(props->sensorDelays.gainDelay==2 && props->sensorDelays.exposureDelay==2);
    std::printf("PASS actual libcamera IMX363 gain code 0..480, 1..16x, black level, 5 menu mappings; max inverse rounding error %u (delay constants tested, actual hardware delay not measured)\n",maxCodeError);
}
