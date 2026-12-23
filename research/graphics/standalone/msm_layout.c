// SPDX-License-Identifier: Apache-2.0
// Link-time fixture only. The Android libraries never include these functions.
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <xf86drm.h>
#include <xf86drmMode.h>
#include <drm_fourcc.h>
#include <msm_drm.h>
#include "drv.h"

static unsigned creates, frames;
static uint32_t width,height,format,pitch;
static size_t requested;
static const char *option;
const char *__wrap_drv_get_os_option(const char *name) {
    return strcmp(name,"vendor.minigbm.debug")==0 ? option : NULL;
}
drmVersionPtr __wrap_drmGetVersion(int fd) {
    assert(fd==73);
    drmVersionPtr v=calloc(1,sizeof(*v));
    assert(v);
    v->name=strdup("msm"); v->name_len=3;
    return v;
}
int __wrap_drmIoctl(int fd,unsigned long cmd,void *arg) {
    assert(fd==73);
    if (cmd==DRM_IOCTL_MODE_ADDFB2) {
        struct drm_mode_fb_cmd2 *fb=arg;
        assert(fb->width==width && fb->height==height && fb->pixel_format==format);
        assert(fb->handles[0]==creates && fb->pitches[0]==pitch && !fb->offsets[0]);
        assert(!fb->modifier[0] && !fb->flags && !fb->handles[1]);
        fb->fb_id=++frames;
        return 0;
    }
    if (cmd==DRM_IOCTL_MSM_GEM_NEW) {
        struct drm_msm_gem_new *req=arg;
        requested=req->size;
        assert(req->flags & MSM_BO_SCANOUT);
        req->handle=++creates;
        return 0;
    }
    if (cmd==DRM_IOCTL_GEM_CLOSE) return 0;
    fprintf(stderr,"unexpected ioctl %lx\n",cmd);
    abort();
}
static void exercise(struct driver *d,unsigned w,unsigned h,uint32_t fmt) {
    requested=0;
    struct bo *bo=drv_bo_create(d,w,h,fmt,BO_USE_RENDERING|BO_USE_SCANOUT);
    assert(bo);
    unsigned stride=drv_bo_get_plane_stride(bo,0);
    size_t size=drv_bo_get_total_size(bo);
    printf("MSM %ux%u format=%08x stride=%u bytes=%zu modifier=%llx\n",w,h,fmt,stride,size,
           (unsigned long long)drv_bo_get_format_modifier(bo));
    assert(requested==size && size>=(size_t)stride*h && stride>=w*4);
    assert(drv_bo_get_num_planes(bo)==1 && !drv_bo_get_plane_offset(bo,0));
    assert(drv_bo_get_width(bo)==w && drv_bo_get_height(bo)==h);
    assert(drv_bo_get_format_modifier(bo)==DRM_FORMAT_MOD_LINEAR);
    width=w; height=h; format=fmt; pitch=stride;
    if (w==1080 && h==2280) assert(pitch==4352);
    if (w==2280 && h==1080) assert(pitch==9216);
    uint32_t handles[4]={drv_bo_get_plane_handle(bo,0).u32};
    uint32_t pitches[4]={stride}, offsets[4]={0}, id=0;
    assert(!drmModeAddFB2(73,w,h,fmt,handles,pitches,offsets,&id,0));
    assert(id && id==frames);
    drv_bo_destroy(bo);
}
int main(int argc, char **argv) {
    setbuf(stdout,NULL);
    option=argc>1 ? argv[1] : NULL;
    printf("minigbm option %s\n",option ? option : "(absent)");
    struct driver *d=drv_create(73,NULL);
    assert(d);
#ifdef ORIGINAL_BACKEND
    struct bo *bo=drv_bo_create(d,1080,2280,DRM_FORMAT_ABGR8888,BO_USE_RENDERING|BO_USE_SCANOUT);
    assert(bo);
    printf("Original MSM scanout modifier=%llx\n",(unsigned long long)drv_bo_get_format_modifier(bo));
    drv_bo_destroy(bo);
    drv_destroy(d);
    return 0;
#endif
    exercise(d,1080,2280,DRM_FORMAT_ABGR8888);
    exercise(d,1080,2280,DRM_FORMAT_XBGR8888);
    exercise(d,2280,1080,DRM_FORMAT_ABGR8888);
    exercise(d,127,65,DRM_FORMAT_ABGR8888);
    assert(creates==4 && frames==4);
    drv_destroy(d);
    return 0;
}

// Bionic's static NDK sysroot omits liblog. Keep logging in the host process.
#include <stdarg.h>
int __android_log_print(int priority, const char *tag, const char *format, ...) {
    (void)priority;
    fprintf(stderr,"%s: ",tag);
    va_list args;
    va_start(args,format);
    int n=vfprintf(stderr,format,args);
    va_end(args);
    return n;
}
int __android_log_vprint(int priority, const char *tag, const char *format, va_list args) {
    (void)priority;
    fprintf(stderr,"%s: ",tag);
    return vfprintf(stderr,format,args);
}
