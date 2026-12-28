#include "drm/FlameAod.h"
#include <xf86drm.h>
#include <cassert>
#include <cstring>
#include <cstdlib>
#include <cmath>
#include <cstdio>
#include <cerrno>
using namespace android::drm_hwcomposer;

struct Fake {
 unsigned req=0, applied=0, error=0, count=3, add_count=0, commits=0;
 bool badname=false,badflags=false,badenum=false,bad_range=false,bad_driver=false;
 bool add_fail=false,commit_fail=false,applied_fail=false,error_after=false;
 unsigned pending=0;
} f;

extern "C" drmVersionPtr drmGetVersion(int) {
 auto* v=static_cast<drmVersionPtr>(calloc(1,sizeof(drmVersion)));
 v->name=strdup(f.bad_driver?"simpledrm":"msm");
 return v;
}
extern "C" void drmFreeVersion(drmVersionPtr v) { free(v->name);free(v); }
extern "C" drmModeObjectPropertiesPtr drmModeObjectGetProperties(int,uint32_t conn,uint32_t type) {
 assert(conn==42 && type==DRM_MODE_OBJECT_CONNECTOR);
 auto* p=static_cast<drmModeObjectPropertiesPtr>(calloc(1,sizeof(drmModeObjectProperties)));
 p->count_props=f.count;p->props=static_cast<uint32_t*>(calloc(f.count,sizeof(uint32_t)));
 p->prop_values=static_cast<uint64_t*>(calloc(f.count,sizeof(uint64_t)));
 for(unsigned i=0;i<f.count;i++) {
  p->props[i]=i+1;
  p->prop_values[i]=(i==0?f.req:i==1?f.applied:f.error);
 }
 return p;
}
extern "C" void drmModeFreeObjectProperties(drmModeObjectPropertiesPtr p) {free(p->props);free(p->prop_values);free(p);}
extern "C" drmModePropertyPtr drmModeGetProperty(int,uint32_t id) {
 static const char* names[]={"FLAME_AOD_REQUEST_V1","FLAME_AOD_APPLIED_V1","FLAME_AOD_ERRNO_V1"};
 static const char* states[]={"NORMAL","LP1_BLACK","LP1_LOW","LP1_HIGH","OFF","UNCERTAIN"};
 auto* p=static_cast<drmModePropertyPtr>(calloc(1,sizeof(drmModePropertyRes)));
 assert(id>=1&&id<=3);p->prop_id=id;
 std::strncpy(p->name,(f.badname&&id==1)?"INVALID":names[id-1],sizeof(p->name)-1);
 if(id==3) {
  p->flags=DRM_MODE_PROP_IMMUTABLE|DRM_MODE_PROP_RANGE;
  p->count_values=2;p->values=static_cast<uint64_t*>(calloc(2,sizeof(uint64_t)));
  p->values[1]=f.bad_range?4000:4095;
 } else {
  p->flags=DRM_MODE_PROP_ENUM|(id==1?DRM_MODE_PROP_ATOMIC:DRM_MODE_PROP_IMMUTABLE);
  if(f.badflags&&id==1)p->flags|=DRM_MODE_PROP_IMMUTABLE;
  p->count_enums=id==1?4:6;
  p->enums=static_cast<drm_mode_property_enum*>(calloc(p->count_enums,sizeof(drm_mode_property_enum)));
  for (unsigned i=0;i<static_cast<unsigned>(p->count_enums);i++) {
   p->enums[i].value=(f.badenum&&id==1&&i==1)?0:i;
   std::strncpy(p->enums[i].name,states[i],sizeof(p->enums[i].name)-1);
  }
 }
 return p;
}
extern "C" void drmModeFreeProperty(drmModePropertyPtr p) {free(p->enums);free(p->values);free(p);}
extern "C" drmModeAtomicReqPtr drmModeAtomicAlloc(void){return reinterpret_cast<drmModeAtomicReqPtr>(malloc(1));}
extern "C" void drmModeAtomicFree(drmModeAtomicReqPtr p){free(p);}
extern "C" int drmModeAtomicAddProperty(drmModeAtomicReqPtr,uint32_t conn,uint32_t id,uint64_t value) {
 assert(conn==42&&id==1&&value<=3);f.add_count++;f.pending=value;return f.add_fail?-1:0;
}
extern "C" int drmModeAtomicCommit(int,drmModeAtomicReqPtr,uint32_t flags,void* user) {
 assert(!flags&&!user);f.commits++;if(f.commit_fail)return -EINVAL;
 f.req=f.pending;if(!f.applied_fail)f.applied=f.pending;
 if(f.error_after)f.error=5;
 return 0;
}
int main() {
 int tests=0;
 for(unsigned req=0;req<4;req++)for(unsigned want=0;want<4;want++) {
  f={};f.req=f.applied=req;
  assert(CommitFlameAod(1,42,static_cast<FlameAodMode>(want)));
  assert(f.applied==want && f.commits==(req!=want?1U:0U));tests++;
 }
 for(int fault=0;fault<11;fault++){
  f={};
  switch(fault) {
   case 0:f.badname=true;break;case 1:f.badflags=true;break;
   case 2:f.badenum=true;break;case 3:f.bad_range=true;break;
   case 4:f.bad_driver=true;break;case 5:f.count=2;break;
   case 6:f.applied=5;break;case 7:f.error=5;break;
   case 8:f.applied=4;break;case 9:f.req=2;break;
   case 10:f.add_fail=true;break;
  }
  assert(!CommitFlameAod(1,42,FlameAodMode::kLow));assert(f.commits==0);tests++;
 }
 for(int fault=0;fault<3;fault++){
  f={};
  if(fault==0)f.commit_fail=true;
  if(fault==1)f.applied_fail=true;
  if(fault==2)f.error_after=true;
  assert(!CommitFlameAod(1,42,FlameAodMode::kLow));assert(f.commits==1);tests++;
 }
 assert(FlameAodBrightnessBin(0)==FlameAodMode::kBlack);
 assert(FlameAodBrightnessBin(-1)==FlameAodMode::kBlack);
 assert(FlameAodBrightnessBin(.001F)==FlameAodMode::kLow);
 assert(FlameAodBrightnessBin(20.F/255.F)==FlameAodMode::kLow);
 assert(FlameAodBrightnessBin(21.F/255.F)==FlameAodMode::kHigh);
 assert(FlameAodBrightnessBin(1)==FlameAodMode::kHigh);
 assert(!FlameAodBrightnessBin(NAN));assert(!FlameAodBrightnessBin(1.01F));tests+=8;
 drmModeModeInfo m{};
 m.clock=159235;m.hdisplay=1080;m.hsync_start=1116;m.hsync_end=1124;m.htotal=1140;
 m.vdisplay=2280;m.vsync_start=2296;m.vsync_end=2300;m.vtotal=2328;m.vrefresh=60;
 assert(FlameAodExact60(m));m.vrefresh=90;assert(!FlameAodExact60(m));tests+=2;
 printf("Actual HWC property transport and status checks: %d PASS\n",tests);
}
