// SPDX-License-Identifier: LGPL-2.1-or-later
#include "flame_raw10.h"
#include <array>
#include <cassert>
#include <cstdio>

int main()
{
	constexpr uint32_t bus[] = { MEDIA_BUS_FMT_SRGGB10_1X10, MEDIA_BUS_FMT_SGRBG10_1X10, MEDIA_BUS_FMT_SGBRG10_1X10, MEDIA_BUS_FMT_SBGGR10_1X10 };
	constexpr uint32_t capture[] = { V4L2_PIX_FMT_SRGGB10P, V4L2_PIX_FMT_SGRBG10P, V4L2_PIX_FMT_SGBRG10P, V4L2_PIX_FMT_SBGGR10P };
	for (int i = 0; i < 4; ++i)
		for (int j = 0; j < 4; ++j)
			assert((libcamera::flame::packedRaw10(bus[i]) == capture[j]) == (i == j));
	static_assert(libcamera::flame::packedRaw10(MEDIA_BUS_FMT_SRGGB10_1X10) != V4L2_PIX_FMT_SRGGB10);
	static_assert(libcamera::flame::packedRaw10(MEDIA_BUS_FMT_SBGGR12_1X12) == 0);
	static_assert(libcamera::flame::packedRaw10(MEDIA_BUS_FMT_YUYV8_2X8) == 0);
	puts("PASS 4 matching mosaic pairs, 12 wrong permutations, unpacked/RAW12/YUV rejection");
}
