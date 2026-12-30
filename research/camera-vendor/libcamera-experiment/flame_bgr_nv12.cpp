// SPDX-License-Identifier: LGPL-2.1-or-later
#include "flame_bgr_nv12.h"
#include <algorithm>
#include <limits>

namespace flame_camera {
namespace {
bool extent(size_t stride, size_t row, size_t rows, size_t capacity, size_t &used)
{
    if (!rows || !row || stride < row || row > capacity)
        return false;
    if ((rows - 1) > (capacity - row) / stride)
        return false;
    used = stride * (rows - 1) + row;
    return true;
}
bool overlaps(const void *a, size_t n, const void *b, size_t m)
{
    auto x = reinterpret_cast<uintptr_t>(a);
    auto v = reinterpret_cast<uintptr_t>(b);
    if (n > std::numeric_limits<uintptr_t>::max() - x ||
        m > std::numeric_limits<uintptr_t>::max() - v)
        return true;
    return x < v + m && v < x + n;
}
uint8_t clip(int value) { return static_cast<uint8_t>(std::clamp(value, 0, 255)); }
struct Coeff {
    int yR, yG, yB, yOffset;
    int uR, uG, uB;
    int vR, vG, vB;
};
// Integer BT.601 coefficients, 8-bit fixed point. Offsets are applied
// before division so signed negative right-shift never enters the math.
constexpr Coeff limited{66, 129, 25, 16, -38, -74, 112, 112, -94, -18};
constexpr Coeff full{77, 150, 29, 0, -43, -85, 128, 128, -107, -21};
uint8_t luma(const uint8_t *p, const Coeff &c)
{
    return clip((c.yR*p[2] + c.yG*p[1] + c.yB*p[0] + 128 + c.yOffset*256) / 256);
}
}

bool bgr24ToNv12(const uint8_t *src, size_t srcBytes, size_t srcStride,
                 uint8_t *y, size_t yBytes, size_t yStride,
                 uint8_t *uv, size_t uvBytes, size_t uvStride,
                 size_t width, size_t height, Bt601Range range)
{
    size_t srcUsed, yUsed, uvUsed;
    if (!src || !y || !uv || !width || !height || (width & 1) || (height & 1) ||
        width > std::numeric_limits<size_t>::max() / 3 ||
        (range != Bt601Range::Full && range != Bt601Range::Limited) ||
        !extent(srcStride, width * 3, height, srcBytes, srcUsed) ||
        !extent(yStride, width, height, yBytes, yUsed) ||
        !extent(uvStride, width, height / 2, uvBytes, uvUsed) ||
        overlaps(src,srcUsed,y,yUsed) || overlaps(src,srcUsed,uv,uvUsed) ||
        overlaps(y,yUsed,uv,uvUsed))
        return false;

    const Coeff &c = range == Bt601Range::Full ? full : limited;
    for (size_t row = 0; row < height; row += 2) {
        const uint8_t *s0 = src + row * srcStride;
        const uint8_t *s1 = s0 + srcStride;
        uint8_t *y0 = y + row * yStride;
        uint8_t *y1 = y0 + yStride;
        uint8_t *outUV = uv + (row / 2) * uvStride;
        for (size_t col = 0; col < width; col += 2) {
            const auto *a = s0 + col * 3;
            const auto *b = a + 3;
            const auto *d = s1 + col * 3;
            const auto *e = d + 3;
            y0[col] = luma(a,c);
            y0[col+1] = luma(b,c);
            y1[col] = luma(d,c);
            y1[col+1] = luma(e,c);
            // Chroma is the average of a non-overlapping 2x2 luma cell.
            // Use channel sums before conversion to minimize rounding error.
            int R=a[2]+b[2]+d[2]+e[2], G=a[1]+b[1]+d[1]+e[1], B=a[0]+b[0]+d[0]+e[0];
            outUV[col] = clip((c.uR*R + c.uG*G + c.uB*B + 128*1024 + 512) / 1024);
            outUV[col+1] = clip((c.vR*R + c.vG*G + c.vB*B + 128*1024 + 512) / 1024);
        }
    }
    return true;
}
}
