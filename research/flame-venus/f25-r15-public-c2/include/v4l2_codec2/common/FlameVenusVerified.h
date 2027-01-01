// SPDX-License-Identifier: BSD-3-Clause
#pragma once
#include <stdint.h>
#include <string_view>
namespace android::flame_venus {
extern const bool kVerified; // accepted evidence AND explicit qualification build; not runtime readiness
extern const char* const kKernelRelease;
extern char kVideoNode[32]; // published once, before release-store of probing state
extern const uint32_t kProfile,kLevel,kWidth,kHeight,kFps,kBitrate;
bool armPublicNode(std::string_view name); // startup worker only
bool publicProbeGate(); // only called by the query worker or a ready decoder
bool publicReadyGate(); // ordinary createComponent/start
bool finishPublicProbe(); // one successful transition after independent actual read-back
void invalidatePublic(); // failure is terminal for this service process
}
