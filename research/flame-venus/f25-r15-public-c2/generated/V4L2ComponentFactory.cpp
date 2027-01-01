// Copyright 2020 The Chromium Authors. All rights reserved.
// Use of this source code is governed by a BSD-style license that can be
// found in the LICENSE file.

//#define LOG_NDEBUG 0
#define LOG_TAG "V4L2ComponentFactory"

#include <v4l2_codec2/v4l2/V4L2ComponentFactory.h>

#ifndef FLAME_C2_LOCAL_PROOF
#include <codec2/hidl/1.0/InputBufferManager.h>
#endif
#include <SimpleC2Interface.h>
#include <log/log.h>

#include <v4l2_codec2/common/Common.h>
#include <v4l2_codec2/common/FlameVenusVerified.h>
#include "PublicCapabilities.h"
#include <v4l2_codec2/components/DecodeInterface.h>
#include <v4l2_codec2/v4l2/V4L2ComponentCommon.h>
#include <v4l2_codec2/v4l2/V4L2DecodeComponent.h>
#include <v4l2_codec2/v4l2/V4L2Device.h>

namespace android {

// static
std::unique_ptr<V4L2ComponentFactory> V4L2ComponentFactory::create(
        const std::string& componentName, std::shared_ptr<C2ReflectorHelper> reflector) {
    ALOGV("%s(%s)", __func__, componentName.c_str());

    if (componentName != android::V4L2ComponentName::kH264Decoder) {
        ALOGE("Invalid component name: %s", componentName.c_str());
        return nullptr;
    }
    if (reflector == nullptr) {
        ALOGE("reflector is null");
        return nullptr;
    }

    return std::make_unique<V4L2ComponentFactory>(componentName, std::move(reflector));
}

V4L2ComponentFactory::V4L2ComponentFactory(const std::string& componentName,
                                           std::shared_ptr<C2ReflectorHelper> reflector)
      : mComponentName(componentName), mReflector(std::move(reflector)) {
#ifndef FLAME_C2_LOCAL_PROOF
    using namespace ::android::hardware::media::c2::V1_0;
    // To minimize IPC, we generally want the codec2 framework to release and
    // recycle input buffers when the corresponding work item is done. However,
    // sometimes it is necessary to provide more input to unblock a decoder.
    //
    // Optimally we would configure this on a per-context basis. However, the
    // InputBufferManager is a process-wide singleton, so we need to configure it
    // pessimistically. Basing the interval on frame timing can be suboptimal if
    // the decoded output isn't being displayed, but that's not a primary use case
    // and few videos will actually rely on this behavior.
    constexpr nsecs_t kMinFrameIntervalNs = 1000000000ull / 60;
    uint32_t delayCount = 0;
    for (auto c : kAllCodecs) {
        delayCount = std::max(delayCount, DecodeInterface::getOutputDelay(c));
    }
    utils::InputBufferManager::setNotificationInterval(delayCount * kMinFrameIntervalNs / 2);
#else
    // Direct in-process C2 has no HIDL IComponentListener or notification
    // IPC. Do not instantiate the stock process-lifetime HIDL singleton:
    // its joinable notification thread is not retired at normal process exit.
    // All local C2Work input ownership and real decode callbacks are unchanged.
#endif
}

c2_status_t V4L2ComponentFactory::createComponent(c2_node_id_t id,
                                                  std::shared_ptr<C2Component>* const component,
                                                  ComponentDeleter deleter) {
    if (mReflector == nullptr || !component) return C2_CORRUPTED;
    // No Binder thread waits for a device, service or property.
    if (!flame_venus::publicReadyGate()) return C2_NOT_FOUND;
    std::shared_ptr<DecodeInterface> intfImpl;
    c2_status_t status = createDecodeInterface(&intfImpl);
    if (status != C2_OK) return status;
    *component = V4L2DecodeComponent::create(mComponentName, id, std::move(intfImpl), deleter);
    return *component ? C2_OK : C2_NO_MEMORY;
}

c2_status_t V4L2ComponentFactory::createInterface(
        c2_node_id_t id, std::shared_ptr<C2ComponentInterface>* const interface,
        InterfaceDeleter deleter) {
    if (!mReflector || !interface) return C2_CORRUPTED;
    std::shared_ptr<DecodeInterface> intfImpl;
    c2_status_t status = createDecodeInterface(&intfImpl);
    if (status != C2_OK) return status;
    *interface = std::shared_ptr<C2ComponentInterface>(
            new SimpleInterface<DecodeInterface>(mComponentName.c_str(),id,std::move(intfImpl)), deleter);
    return C2_OK;
}

c2_status_t V4L2ComponentFactory::createDecodeInterface(
        std::shared_ptr<DecodeInterface>* intfImpl) {
    // Immutable exact observed fixture metadata; actual device query only in late worker.
    const auto caps = flame_venus::observedAvcCapabilities();
    if (caps.supportedProfiles.empty() || caps.supportedLevels.empty()) {
        return C2_NOT_FOUND;
    }

    *intfImpl = std::make_shared<DecodeInterface>(mComponentName, mReflector, caps);
    if (*intfImpl == nullptr) {
        return C2_NO_MEMORY;
    }

    return (*intfImpl)->status();
}

}  // namespace android
