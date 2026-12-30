// SPDX-License-Identifier: LGPL-2.1-or-later
#pragma once
#include <cstddef>
#include <cstdint>

namespace flame_camera {
// Convert actual little-endian libcamera RGB888 bytes (B,G,R order) into
// NV12. Caller owns valid mapped buffers, waits acquisition fences before
// access, and brackets DMA-BUF CPU access with real synchronization.
// This helper does NOT access or open a camera, lock buffers or publish IDs.
enum class Bt601Range { Limited, Full };
bool bgr24ToNv12(const uint8_t *src, size_t srcBytes, size_t srcStride,
                 uint8_t *y, size_t yBytes, size_t yStride,
                 uint8_t *uv, size_t uvBytes, size_t uvStride,
                 size_t width, size_t height, Bt601Range range);
}
