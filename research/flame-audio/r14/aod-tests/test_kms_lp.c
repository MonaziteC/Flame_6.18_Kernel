#include <stdbool.h>
#include <errno.h>
#include <assert.h>
#include <stdio.h>
#include <drm/drm_flame_lp.h>
int main(void) {
 int tests=0;
 unsigned int req;
 /* Normal modesets (including 90Hz) and normal off are unchanged. */
 for (int mode=0;mode<2;mode++) {
  req=0; assert(!drm_flame_lp_validate(0,&req,0,true,true,true,true,mode)); tests++;
 }
 /* Every LP request is a separate active 60Hz transition, verified previous state. */
 for(unsigned int old=0;old<=3;old++)
 for(unsigned int want=0;want<=3;want++){
   if(!old&&!want)continue;
   req=want;
   assert(!drm_flame_lp_validate(old,&req,old,true,true,false,true,true)); tests++;
   req=want; assert(drm_flame_lp_validate(old,&req,old,true,true,false,true,false)==-EINVAL);tests++;
   req=want; assert(drm_flame_lp_validate(old,&req,old,true,true,true,true,true)==-EINVAL);tests++;
   req=want; assert(drm_flame_lp_validate(old,&req,old,false,true,false,true,true)==-EINVAL);tests++;
   req=want; assert(drm_flame_lp_validate(old,&req,old,true,true,false,false,true)==-EINVAL);tests++;
   req=want; assert(!drm_flame_lp_validate(old,&req,5,true,false,true,false,false)&&req==0);tests++;
   if(old!=want) {
    req=want; assert(drm_flame_lp_validate(old,&req,5,true,true,false,true,true)==-EIO);tests++;
    req=want; assert(drm_flame_lp_validate(old,&req,4,true,true,false,true,true)==-EIO);tests++;
   }
 }
 req=1; assert(drm_flame_lp_validate(0,&req,4,false,false,false,false,false)==-EINVAL);tests++;
 req=0; assert(drm_flame_lp_validate(0,&req,5,true,true,true,true,true)==-EIO);tests++;
 req=4; assert(drm_flame_lp_validate(0,&req,0,true,true,false,true,true)==-EINVAL);tests++;
 printf("KMS LP policy: %d PASS\n",tests);
}
