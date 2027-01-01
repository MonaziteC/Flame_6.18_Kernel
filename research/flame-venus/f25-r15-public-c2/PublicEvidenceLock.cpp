// SPDX-License-Identifier: BSD-3-Clause
// Source-only fail-closed default. Private generated release lock is separate.
#include "PublicEvidenceLock.h"
#include <linux/v4l2-controls.h>
namespace flame::public_c2 {
const bool kEnabled=false;
const char kKernel[]="";
const char kNativeEvidenceSha256[]="";
const char kLocalC2EvidenceSha256[]="";
// Exact physically exercised test envelope, not a broad Level3 capability.
const uint32_t kWidth=320,kHeight=192,kFps=8;
const uint32_t kV4L2Profile=V4L2_MPEG_VIDEO_H264_PROFILE_CONSTRAINED_BASELINE;
const uint32_t kV4L2Level=V4L2_MPEG_VIDEO_H264_LEVEL_3_0;
const FilePin kModules[]={{"/vendor/lib/modules/flame-public/flame_venus_gate.ko",""},{"/vendor/lib/modules/flame-public/venus-core.ko",""},{"/vendor/lib/modules/flame-public/venus-dec.ko",""}};
const FilePin kFirmware[]={{"/vendor/firmware/venus.mdt",""},{"/vendor/firmware/venus.b00",""},{"/vendor/firmware/venus.b01",""},{"/vendor/firmware/venus.b02",""},{"/vendor/firmware/venus.b03",""},{"/vendor/firmware/venus.b04",""}};
}
