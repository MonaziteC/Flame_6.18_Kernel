// SPDX-License-Identifier: BSD-3-Clause
#include "PublicEvidenceLock.h"
namespace flame::public_c2 {
const bool kEnabled = false;
const char kKernel[] = "";
const char kNativeEvidenceSha256[] = "";
const char kLocalC2EvidenceSha256[] = "";
const uint32_t kWidth = 0, kHeight = 0, kFps = 0;
const uint32_t kV4L2Profile = 0, kV4L2Level = 0;
// No maximum bitrate/performance claim from a single short fixture.
const FilePin kModules[] = {
    {"/vendor/lib/modules/flame-public/flame_venus_gate.ko", ""},
    {"/vendor/lib/modules/flame-public/venus-core.ko", ""},
    {"/vendor/lib/modules/flame-public/venus-dec.ko", ""},
};
const FilePin kFirmware[] = {
    {"/vendor/firmware/venus.mdt", ""},
    {"/vendor/firmware/venus.b00", ""},
    {"/vendor/firmware/venus.b01", ""},
    {"/vendor/firmware/venus.b02", ""},
    {"/vendor/firmware/venus.b03", ""},
    {"/vendor/firmware/venus.b04", ""},
};
}
