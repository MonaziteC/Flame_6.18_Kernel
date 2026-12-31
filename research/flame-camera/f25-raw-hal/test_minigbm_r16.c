/* Host fixture of actual msm backend combination and metadata math. No ioctl. */
#define DRV_MSM 1
#include <assert.h>
#include <stdio.h>
#include "msm.c"
#include "drv_get_combination.inc" /* exact function extracted from pinned drv.c */
int main(void) {
 for (int compressed=0;compressed<=1;compressed++) {
  struct driver driver={.compression=compressed,.combos=drv_array_init(sizeof(struct combination))};
  assert(driver.combos&&msm_init(&driver)==0);
  uint64_t allowed=BO_USE_CAMERA_WRITE|BO_USE_SW_WRITE_OFTEN|BO_USE_SW_READ_OFTEN;
  struct combination *combo=drv_get_combination(&driver,DRM_FORMAT_R16,allowed);
  assert(combo&&!combo->metadata.tiling&&combo->metadata.modifier==DRM_FORMAT_MOD_LINEAR);
  uint64_t denied[]={BO_USE_TEXTURE,BO_USE_RENDERING,BO_USE_SCANOUT,BO_USE_CAMERA_READ,BO_USE_HW_VIDEO_ENCODER,BO_USE_HW_VIDEO_DECODER,BO_USE_FRONT_RENDERING,BO_USE_GPU_DATA_BUFFER};
  for (size_t i=0;i<sizeof(denied)/sizeof(*denied);i++) assert(!drv_get_combination(&driver,DRM_FORMAT_R16,allowed|denied[i]));
  struct bo bo={.drv=&driver,.meta={.width=4032,.height=3024,.format=DRM_FORMAT_R16,.num_planes=1,.use_flags=allowed}};
  msm_calculate_layout(&bo);
  assert(bo.meta.num_planes==1&&bo.meta.strides[0]>=8064&&bo.meta.strides[0]%32==0&&bo.meta.offsets[0]==0);
  assert(bo.meta.sizes[0]>=((size_t)bo.meta.strides[0]*3023+8064)&&bo.meta.total_size>=bo.meta.sizes[0]);
  assert(drv_get_combination(&driver,DRM_FORMAT_NV12,allowed));
  printf("R16 compression=%d stride=%u extent=%u alloc=%zu linear camera+CPU only PASS\n",compressed,bo.meta.strides[0],bo.meta.sizes[0],bo.meta.total_size);
  drv_array_destroy(driver.combos);
 }
}
