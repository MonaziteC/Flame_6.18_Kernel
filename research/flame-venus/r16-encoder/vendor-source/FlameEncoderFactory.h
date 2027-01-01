/* SPDX-License-Identifier: BSD-3-Clause */
#pragma once
#include "FlameEncoderBridge.h"
#include <C2ComponentFactory.h>
#include <util/C2InterfaceHelper.h>
#include <memory>
#include <string>
#include <vector>
namespace android::flame_encoder {
struct Proof {
 Geometry geometry;
 const char* name;
 const char* kernelRelease;
 const char* nativeReceiptSha256; // exact native/bitstream/END evidence private digest
 const char* kernelNotesSha256;
 const char* coreModuleSha256;
 const char* decoderModuleSha256;
 const char* encoderModuleSha256;
 const char* ordinaryAppReceiptSha256; // must be independently proven before global trait
};
// Empty by default. Only an independently reviewed real native receipt may
// generate entries. Never add a fixture or a platform table to this lock.
const std::vector<Proof>& approvedNativeProofs();
std::vector<std::string> approvedNativeEncoderNames();
std::vector<std::string> approvedPublicEncoderNames();
std::unique_ptr<C2ComponentFactory> createQualificationEncoderFactory(const std::string& name, std::shared_ptr<C2ReflectorHelper> reflector);
std::unique_ptr<C2ComponentFactory> createEncoderFactory(const std::string& name,
                                                        std::shared_ptr<C2ReflectorHelper> reflector);
}
