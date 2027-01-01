// SPDX-License-Identifier: BSD-3-Clause
#pragma once
#include <v4l2_codec2/common/Common.h>
namespace android::flame_venus {
// Pure immutable metadata from already verified fixture, no device syscall.
SupportedCapabilities observedAvcCapabilities();
bool matchesObservedAvc(const SupportedCapabilities& caps);
}
