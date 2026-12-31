// SPDX-License-Identifier: BSD-3-Clause
#pragma once
#include <stdint.h>
// This alternate header must precede the dormant production header only
// for the three local proof TUs. No const/nonconst ODR alias or production gate.
namespace android::flame_venus {
bool localProofGate();
extern const char kKernelRelease[];
extern char kVideoNode[32];
extern const uint32_t kProfile, kLevel, kWidth, kHeight, kFps, kBitrate;
}
