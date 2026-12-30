// SPDX-License-Identifier: LGPL-2.1-or-later
// Compile inside the exact Android 17 vendor HAL build against libui and the
// real generated graphics-common AIDL headers, not the public app NDK.
#include "flame_cros_layout.h"

#include <ui/GraphicBufferMapper.h>
#include <ui/GraphicTypes.h>
#include <vector>
namespace flame_camera {
bool queryAndValidateMapper5Nv(buffer_handle_t imported,uint32_t format,
                               uint64_t width,uint64_t height,uint64_t requiredStride,
                               NvLayout &result)
{
    if(!imported) return false;
    auto &mapper=android::GraphicBufferMapper::get();
    MapperMeta meta{};
    std::vector<android::ui::PlaneLayout> planes;
    if(mapper.getPixelFormatFourCC(imported,&meta.format)!=android::OK ||
       mapper.getPixelFormatModifier(imported,&meta.modifier)!=android::OK ||
       mapper.getWidth(imported,&meta.width)!=android::OK ||
       mapper.getHeight(imported,&meta.height)!=android::OK ||
       mapper.getAllocationSize(imported,&meta.allocation)!=android::OK ||
       mapper.getProtectedContent(imported,&meta.protectedContent)!=android::OK ||
       mapper.getPlaneLayouts(imported,&planes)!=android::OK || planes.size()!=2)
        return false;
    for(size_t i=0;i<2;i++){
        const auto &p=planes[i];
        if(p.offsetInBytes<0 || p.strideInBytes<=0 || p.totalSizeInBytes<=0 ||
           p.widthInSamples<=0 || p.heightInSamples<=0 || p.sampleIncrementInBits<=0)
            return false;
        meta.plane[i] = {uint64_t(p.offsetInBytes),uint64_t(p.strideInBytes),uint64_t(p.totalSizeInBytes),
                         uint64_t(p.widthInSamples),uint64_t(p.heightInSamples),uint64_t(p.sampleIncrementInBits)};
    }
    return validateNvLayout(imported,meta,format,width,height,requiredStride,result);
}
}
