/* SPDX-License-Identifier: BSD-3-Clause */
#include "FlameEncoderFactory.h"
namespace android::flame_encoder {
const std::vector<Proof>& approvedNativeProofs(){
 static const std::vector<Proof> none;return none; // native R16 hardware NOT TESTED
}
}
