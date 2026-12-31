// SPDX-License-Identifier: BSD-3-Clause
// Public-cold candidate variant only. Rebuild all dependent TUs; never mix local ELF.
#pragma once
#include <stdint.h>
#include <string_view>
namespace android::flame_venus {
extern const bool kVerified;
extern const char *const kKernelRelease;
extern char kVideoNode[32];
extern const uint32_t kProfile,kLevel,kWidth,kHeight,kFps,kBitrate;
// Called only by sole startup worker, before immutable store publication.
bool armPublicNode(std::string_view name);
}
