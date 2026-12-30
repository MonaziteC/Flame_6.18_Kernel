// SPDX-License-Identifier: LGPL-2.1-or-later
#pragma once
#include <array>
#include <cstdint>
#include <cutils/native_handle.h>

namespace flame_camera {
constexpr uint32_t fourcc(char a,char b,char c,char d) {
    return uint32_t(a)|(uint32_t(b)<<8)|(uint32_t(c)<<16)|(uint32_t(d)<<24);
}
constexpr uint32_t kNv12=fourcc('N','V','1','2'), kNv21=fourcc('N','V','2','1');
struct PlaneMeta { uint64_t offset, stride, size, samplesW, samplesH, bitIncrement; };
struct MapperMeta {
    uint32_t format;
    uint64_t modifier, width, height, allocation, protectedContent;
    std::array<PlaneMeta,2> plane;
};
struct PlaneLayout { int fd; uint64_t offset, stride, size; };
struct NvLayout { std::array<PlaneLayout,2> plane; };
// Only on imported, lifetime-owned handles from GraphicBufferMapper.
// Metadata MUST come from successful Mapper5 queries; never invent it from
// width or a bare fd. For direct ISP streams pass exact requiredStride;
// postprocess/copy paths may pass 0 and must consume the returned row strides.
bool validateNvLayout(buffer_handle_t imported,const MapperMeta &meta,
                      uint32_t expectedFormat,uint64_t expectedWidth,uint64_t expectedHeight,
                      uint64_t requiredStride,NvLayout &result);
// Platform-only wrapper: calls real libui metadata query APIs on an imported
// handle, then applies validateNvLayout. Requires matching vendor build.
bool queryAndValidateMapper5Nv(buffer_handle_t imported,uint32_t format,
                               uint64_t width,uint64_t height,uint64_t requiredStride,
                               NvLayout &result);
}
