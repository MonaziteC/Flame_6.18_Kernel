// SPDX-License-Identifier: BSD-3-Clause
#pragma once
#include "EncoderStoreIntegration.h"
#include "FlameEncoderFactory.h"
#include "PublicEvidenceLock.h"
#include "EncoderTarget.h"
#include <set>
namespace joint {
namespace enc = android::flame_encoder;
namespace pin = flame::public_c2;
inline bool eligible() {
    const auto names = enc::approvedNativeEncoderNames();
    const auto& proofs = enc::approvedNativeProofs();
    if (proofs.empty() || names.size()!=proofs.size() ||
        !pin::completeEvidence() || !pin::sha256Literal(kEncoderSha)) return false;
    std::set<std::string> remaining(names.begin(),names.end());
    for (const auto& p:proofs) {
        const auto& g=p.geometry;
        std::string expected=g.fourcc==V4L2_PIX_FMT_H264 ?
            "c2.flame.venus.avc.encoder." : "c2.flame.venus.hevc.encoder.";
        expected+=std::to_string(g.width)+"x"+std::to_string(g.height);
        if (!p.name || p.name!=expected || !remaining.erase(expected) ||
            std::string(p.kernelRelease)!=pin::kKernel ||
            std::string(p.kernelNotesSha256)!=pin::kKernelNotesSha256 ||
            std::string(p.coreModuleSha256)!=pin::kModules[1].sha256 ||
            std::string(p.decoderModuleSha256)!=pin::kModules[2].sha256 ||
            std::string(p.encoderModuleSha256)!=kEncoderSha) return false;
    }
    return remaining.empty();
}
inline bool encoderMetadata(const std::shared_ptr<C2ComponentStore>& store,
                            const std::string& name,const std::string& mime) {
    for (const auto& p:enc::approvedNativeProofs()) {
        if(name!=p.name) continue;
        const auto& g=p.geometry;
        const bool avc=g.fourcc==V4L2_PIX_FMT_H264;
        std::shared_ptr<C2ComponentInterface> i;
        if(mime!=(avc?"video/avc":"video/hevc") ||
           store->createInterface(name,&i)!=C2_OK || !i || i->getName()!=name) return false;
        C2StreamPictureSizeInfo::input size(0u,0u,0u);
        C2StreamProfileLevelInfo::output pl(0u,C2Config::PROFILE_UNUSED,C2Config::LEVEL_UNUSED);
        C2StreamFrameRateInfo::output fps(0u,0.f);
        C2StreamBitrateInfo::output rate(0u,0u);
        std::vector<std::unique_ptr<C2Param>> heap;
        return i->query_vb({&size,&pl,&fps,&rate},{},C2_DONT_BLOCK,&heap)==C2_OK &&
            size.width==g.width && size.height==g.height &&
            fps.value==float(g.fps) && rate.value==g.bitrate &&
            pl.profile==(avc?C2Config::PROFILE_AVC_CONSTRAINED_BASELINE:C2Config::PROFILE_HEVC_MAIN) &&
            pl.level==(avc?C2Config::LEVEL_AVC_3_1:C2Config::LEVEL_HEVC_MAIN_3_1);
    }
    return false;
}
}
