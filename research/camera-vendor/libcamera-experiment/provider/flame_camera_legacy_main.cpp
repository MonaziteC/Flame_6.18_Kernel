// SPDX-License-Identifier: Apache-2.0
// Genuine AOSP HAL3 legacy provider transport. No virtual camera or IDs.
#include <binder/ProcessState.h>
#include <hidl/HidlTransportSupport.h>
#include <log/log.h>
#include "CameraProvider_2_4.h"
#include "LegacyCameraProviderImpl_2_4.h"

int main() {
    using namespace android::hardware::camera::provider::V2_4::implementation;
    using Provider = CameraProvider<LegacyCameraProviderImpl_2_4>;
    android::ProcessState::initWithDriver("/dev/vndbinder");
    android::hardware::configureRpcThreadpool(6, true);
    android::sp<Provider> provider = android::sp<Provider>::make();
    if (!provider || provider->isInitFailed()) {
        ALOGE("Flame camera module initialization failed; no provider registered");
        return 1;
    }
    if (provider->registerAsService("legacy/0") != android::OK) {
        ALOGE("Flame camera provider could not register as legacy/0");
        return 2;
    }
    android::hardware::joinRpcThreadpool();
    return 3;
}
