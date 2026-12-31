// Copyright 2020 The Chromium Authors. All rights reserved.
// Use of this source code is governed by a BSD-style license that can be
// found in the LICENSE file.

//#define LOG_NDEBUG 0
#define LOG_TAG "VideoFrame"

#include <v4l2_codec2/components/VideoFrame.h>

#include <C2AllocatorGralloc.h>
#include <ui/GraphicBuffer.h>
#include <log/log.h>
#include <ui/GraphicBufferMapper.h>
#include <sys/stat.h>
#include <unistd.h>
#include <v4l2_codec2/common/FlameNv12Copy.h>
#include <array>
#include <cstdio>
#include <inttypes.h>
#include <limits>

namespace android {

// static
std::unique_ptr<VideoFrame> VideoFrame::Create(std::shared_ptr<C2GraphicBlock> block) {
    if (!block || !block->handle()) {
        std::fprintf(stderr, "C2_COPY_FAIL stage=create_handle block=%d\n", bool(block));
        return nullptr;
    }

    std::vector<int> fds;
    const C2Handle* const handle = block->handle();
    for (int i = 0; i < handle->numFds; i++) {
        fds.emplace_back(handle->data[i]);
    }

    return std::unique_ptr<VideoFrame>(new VideoFrame(std::move(block), std::move(fds)));
}

VideoFrame::VideoFrame(std::shared_ptr<C2GraphicBlock> block, std::vector<int> fds)
      : mGraphicBlock(std::move(block)), mFds(fds) {}

VideoFrame::~VideoFrame() = default;

const std::vector<int>& VideoFrame::getFDs() const {
    return mFds;
}

void VideoFrame::setVisibleRect(const Rect& visibleRect) {
    mVisibleRect = visibleRect;
}

const Rect& VideoFrame::getVisibleRect() const {
    return mVisibleRect;
}

void VideoFrame::setBitstreamId(int32_t bitstreamId) {
    mBitstreamId = bitstreamId;
}

int32_t VideoFrame::getBitstreamId() const {
    return mBitstreamId;
}

C2ConstGraphicBlock VideoFrame::getGraphicBlock() {
    return mGraphicBlock->share(C2Rect(mVisibleRect.width(), mVisibleRect.height()), C2Fence());
}

// SPDX-License-Identifier: Apache-2.0
// Include the following headers in VideoFrame.cpp:
// <C2AllocatorGralloc.h>, <ui/GraphicBufferMapper.h>, <ui/GraphicBuffer.h>,
// <v4l2_codec2/common/FlameNv12Copy.h>, <array>, <limits>.
// Method definition belongs in namespace android.
//
// The source is a completed, still-dequeued V4L2 MMAP capture buffer.
// Destination C2 block is fetched with CPU_WRITE, exact visible rectangle.
// Map is scoped; the block must not be shared and src must not be requeued
// until this function returns. No DRM/import to the decoder domain.

bool VideoFrame::copyVenusMmap(const void* source, size_t mapped, size_t used,
                               size_t offset, uint32_t codedW, uint32_t codedH,
                               uint32_t stride, uint32_t visibleW,
                               uint32_t visibleH) const {
    using namespace flame::codec;
    // Local proof stderr metadata only: no buffer bytes, handles, addresses.
    const auto fail = [&](const char* stage, int64_t detail = 0) {
        std::fprintf(stderr, "C2_COPY_FAIL stage=%s detail=%" PRId64
                     " coded=%ux%u visible=%ux%u stride=%u mapped=%zu used=%zu offset=%zu\n",
                     stage, detail, codedW, codedH, visibleW, visibleH, stride,
                     mapped, used, offset);
        return false;
    };
    if (!mGraphicBlock || !mGraphicBlock->handle() || !codedW || !codedH ||
        !visibleW || !visibleH || visibleW > codedW || visibleH > codedH ||
        ((codedW | codedH | visibleW | visibleH) & 1u)) return fail("input_dimensions");
    size_t alignedHeight, uvOffset;
    if (!add(size_t(codedH), 31, alignedHeight) ||
        !mul(size_t(stride), alignedHeight & ~size_t(31), uvOffset))
        return fail("source_uv_offset_overflow");
    Nv12Frame frame{};
    if (!fromMmapSingleNv12(static_cast<const uint8_t*>(source), mapped, used,
                             offset, 0, uvOffset, stride, stride, codedW,
                             codedH, frame)) return fail("source_mmap_nv12_bounds");

    // The C2 gralloc wrapper is the real one supplied by the platform.
    // Its exported functions and C2GraphicBlock methods exist in the
    // device's actual Android17 libcodec2_vndk.so (validated ARM64 symbols).
    const C2Handle* c2Handle = mGraphicBlock->handle();
    uint32_t width = 0, height = 0, format = 0, rowStride = 0, generation = 0, slot = 0;
    uint64_t usage = 0, id = 0;
    _UnwrapNativeCodec2GrallocMetadata(c2Handle, &width, &height, &format,
                                      &usage, &rowStride, &generation, &id, &slot);
    if (width < visibleW || height < visibleH || !rowStride) return fail("c2_handle_metadata");
    native_handle_t* raw = UnwrapNativeCodec2GrallocHandle(c2Handle);
    if (!raw) return fail("unwrap_native_handle");
    if (raw->numFds < 1) {
        native_handle_delete(raw);
        return fail("native_handle_no_fds");
    }
    sp<GraphicBuffer> graphic = new GraphicBuffer(raw, GraphicBuffer::CLONE_HANDLE,
                                                   width, height, format, 1, usage,
                                                   rowStride);
    native_handle_delete(raw);
    const auto graphicStatus = graphic->initCheck();
    if (graphicStatus != OK || !graphic->handle) return fail("graphic_buffer_import", graphicStatus);

    // Read actual Mapper5 plane extents before locking the C2 write view.
    // Do not infer allocation extents from dimensions or c2 maxOffset:
    // they describe access patterns, not an allocator bounds check.
    auto& mapper = GraphicBufferMapper::get();
    uint64_t mapperWidth = 0, mapperHeight = 0, modifier = 0, allocation = 0;
    uint32_t fourcc = 0;
    std::vector<ui::PlaneLayout> planes;
    // Preserve the exact original call order and short-circuit checks.
    auto status = mapper.getWidth(graphic->handle, &mapperWidth);
    if (status != OK) return fail("mapper_width", status);
    status = mapper.getHeight(graphic->handle, &mapperHeight);
    if (status != OK) return fail("mapper_height", status);
    if (mapperWidth != width || mapperHeight != height) return fail("mapper_dimension_mismatch");
    status = mapper.getPixelFormatFourCC(graphic->handle, &fourcc);
    if (status != OK) return fail("mapper_fourcc", status);
    status = mapper.getPixelFormatModifier(graphic->handle, &modifier);
    if (status != OK) return fail("mapper_modifier", status);
    if (modifier != 0) return fail("mapper_nonlinear_modifier");
    status = mapper.getAllocationSize(graphic->handle, &allocation);
    if (status != OK) return fail("mapper_allocation_size", status);
    if (!allocation || allocation > std::numeric_limits<size_t>::max())
        return fail("mapper_allocation_bounds");
    status = mapper.getPlaneLayouts(graphic->handle, &planes);
    if (status != OK) return fail("mapper_plane_layout", status);
    if (planes.size() != 2 && planes.size() != 3) return fail("mapper_plane_count", planes.size());
    const auto code = [](char a, char b, char c, char d) constexpr {
        return static_cast<uint32_t>(a) | (static_cast<uint32_t>(b) << 8) |
            (static_cast<uint32_t>(c) << 16) | (static_cast<uint32_t>(d) << 24);
    };
    if (fourcc != code('N','V','1','2') && fourcc != code('N','V','2','1') &&
        fourcc != code('Y','U','1','2') && fourcc != code('Y','V','1','2'))
        return fail("mapper_fourcc_unsupported", fourcc);

    {
        auto acquired = mGraphicBlock->map();
        const auto waitStatus = acquired.wait(1000000000LL);
        if (waitStatus != C2_OK) return fail("c2_map_fence", waitStatus);
        C2GraphicView view = acquired.get();
        const auto viewStatus = view.error();
        if (viewStatus != C2_OK || view.width() < visibleW || view.height() < visibleH)
            return fail("c2_view_error_or_size", viewStatus);
        const C2Rect crop = view.crop();
        if (crop.left || crop.top || crop.width < visibleW || crop.height < visibleH)
            return fail("c2_crop");
        const C2PlanarLayout layout = view.layout();
        auto data = view.data();
        if (!data || layout.type != C2PlanarLayout::TYPE_YUV ||
            layout.numPlanes != 3 || layout.rootPlanes != planes.size())
            return fail("c2_layout_type_or_count", layout.numPlanes);

        std::array<Plane,3> out{};
        std::array<size_t,3> physicalIndex{};
        std::array<size_t,3> componentOffset{};
        constexpr char componentName[] = "android.hardware.graphics.common.PlaneLayoutComponentType";
        // PlaneLayoutComponentType: official graphics-common Y=1, CB=2, CR=4.
        // Match by channel identity, independent of mapper storage ordering.
        constexpr std::array<int64_t,3> componentValues{1,2,4};
        constexpr std::array<C2PlaneInfo::channel_t,3> channel{
            C2PlaneInfo::CHANNEL_Y, C2PlaneInfo::CHANNEL_CB, C2PlaneInfo::CHANNEL_CR};
        for (size_t i=0; i<3; ++i) {
            const C2PlaneInfo info = layout.planes[i];
            const size_t subsample = i ? 2 : 1;
            if (!data[i] || info.channel != channel[i] || info.rowInc <= 0 ||
                info.colInc <= 0 || info.rowSampling != subsample ||
                info.colSampling != subsample || info.allocatedDepth != 8 ||
                info.bitDepth != 8 || info.rightShift != 0)
                return fail("c2_channel_sampling_depth", i);

            bool found = false;
            for (size_t pi=0; pi<planes.size(); ++pi) {
                const auto& p = planes[pi];
                for (const auto& c : p.components) {
                    if (c.type.name != componentName || c.type.value != componentValues[i])
                        continue;
                    if (found || p.offsetInBytes < 0 || p.totalSizeInBytes <= 0 ||
                        p.strideInBytes != info.rowInc ||
                        p.sampleIncrementInBits != int64_t(info.colInc) * 8 ||
                        p.horizontalSubsampling != int64_t(subsample) ||
                        p.verticalSubsampling != int64_t(subsample) ||
                        p.widthInSamples < int64_t(visibleW/subsample) ||
                        p.heightInSamples < int64_t(visibleH/subsample) ||
                        c.sizeInBits != 8 || c.offsetInBits < 0 ||
                        c.offsetInBits % 8 || c.offsetInBits >= p.sampleIncrementInBits ||
                        uint64_t(p.offsetInBytes) > allocation ||
                        uint64_t(p.totalSizeInBytes) > allocation - uint64_t(p.offsetInBytes))
                        return fail("mapper_component_layout_or_bounds", i);
                    const size_t component = size_t(c.offsetInBits/8);
                    if (component >= size_t(p.totalSizeInBytes))
                        return fail("mapper_component_offset", i);
                    size_t extentBytes;
                    if (!extent(visibleH/subsample, visibleW/subsample,
                                size_t(info.colInc), size_t(info.rowInc),
                                extentBytes) ||
                        extentBytes > size_t(p.totalSizeInBytes)-component)
                        return fail("mapper_component_extent", i);
                    out[i] = {data[i], size_t(p.totalSizeInBytes)-component,
                              size_t(info.rowInc), size_t(info.colInc),
                              info.allocatedDepth, info.bitDepth, info.rightShift};
                    physicalIndex[i] = pi;
                    componentOffset[i] = component;
                    found = true;
                }
            }
            if (!found) return fail("mapper_component_missing", i);
        }
        // Confirm C2 component roots and pointer relations agree with the
        // real mapper's component grouping. No aliased Y and UV allocation.
        size_t roots = 0;
        for (size_t i=0; i<3; ++i) {
            const auto info = layout.planes[i];
            const size_t ri=info.rootIx;
            if (ri>=3 || layout.planes[ri].rootIx!=ri || layout.planes[ri].offset!=0 ||
                physicalIndex[i]!=physicalIndex[ri] ||
                componentOffset[i]<componentOffset[ri] ||
                info.offset!=componentOffset[i]-componentOffset[ri])
                return fail("c2_root_layout_mismatch", i);
            const uintptr_t rootAddress=reinterpret_cast<uintptr_t>(data[ri]);
            if (rootAddress>std::numeric_limits<uintptr_t>::max()-info.offset ||
                reinterpret_cast<uintptr_t>(data[i])!=rootAddress+info.offset)
                return fail("c2_root_pointer_relation", i);
            if (ri==i) ++roots;
            for (size_t j=0;j<i;++j)
                if ((physicalIndex[i]==physicalIndex[j]) !=
                    (layout.planes[i].rootIx==layout.planes[j].rootIx))
                    return fail("c2_root_group_mismatch", i);
        }
        if (roots!=planes.size() || physicalIndex[0]==physicalIndex[1] ||
            physicalIndex[0]==physicalIndex[2])
            return fail("c2_root_alias_or_count");
        const auto copyResult = copyNv12To420(frame, Crop{0,0,visibleW,visibleH},
                Yuv420{out[0],out[1],out[2],visibleW,visibleH});
        if (copyResult != CopyResult::Ok)
            return fail("nv12_to_yuv420_copy_contract", static_cast<int>(copyResult));
    } // CPU write view unmaps/synchronizes before the caller publishes block.
    return true;
}

}  // namespace android
