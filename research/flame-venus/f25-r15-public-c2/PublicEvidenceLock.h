// SPDX-License-Identifier: BSD-3-Clause
#pragma once
#include <stdint.h>

namespace flame::public_c2 {
// Deliberately disabled. A subsequent independently reviewed cold release
// must replace this exact source with evidence from real native AND local C2
// frame/PTS/EOS/END PASS and matching new boot artifacts. No runtime override.
extern const bool kEnabled;
extern const char kKernel[], kNativeEvidenceSha256[], kLocalC2EvidenceSha256[];
extern const uint32_t kWidth,kHeight,kFps,kV4L2Profile,kV4L2Level;
struct FilePin { const char* path; const char* sha256; };
extern const FilePin kModules[3],kFirmware[6];
inline bool sha256Literal(const char* s) {
    if (!s) return false;
    for (unsigned i=0; i<64; ++i)
        if (!(s[i]>='0'&&s[i]<='9') && !(s[i]>='a'&&s[i]<='f')) return false;
    return s[64]=='\0';
}
inline bool completeEvidence() {
    if (!kEnabled || !kKernel[0] || !sha256Literal(kNativeEvidenceSha256) ||
        !sha256Literal(kLocalC2EvidenceSha256) || !kWidth || !kHeight ||
        !kFps || !kV4L2Profile || !kV4L2Level) return false;
    for (const auto& p:kModules) if(!sha256Literal(p.sha256)) return false;
    for (const auto& p:kFirmware) if(!sha256Literal(p.sha256)) return false;
    return true;
}
} // namespace flame::public_c2
