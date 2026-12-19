// SPDX-License-Identifier: GPL-2.0-only
#define main flame_unused_witness
#include "../graphics/kms_witness.c"
#undef main
static int card=-1;
static uint32_t current;
static struct pipe s={
        .pitch=ALIGN(WIDTH,64)*4,
        .conn={{.name="CRTC_ID"}},
        .c={{.name="ACTIVE"},{.name="MODE_ID"},{.name="OUT_FENCE_PTR"}},
        .p={{.name="CRTC_ID"},{.name="FB_ID"},{.name="CRTC_X"},{.name="CRTC_Y"},
            {.name="CRTC_W"},{.name="CRTC_H"},{.name="SRC_X"},{.name="SRC_Y"},
            {.name="SRC_W"},{.name="SRC_H"},{.name="IN_FENCE_FD"}},
    };

int flame_open(void) {
    for(int n=0;n<64;n++){
        char path[48];snprintf(path,sizeof(path),"/dev/dri/card%d",n);
        int fd=dev(path,false);
        if(fd<0)continue;
        if(!checked_name(fd,"simpledrm")){card=fd;break;}
        close(fd);
    }
    if(card<0)return -1;
    struct drm_set_client_cap cap={.capability=DRM_CLIENT_CAP_UNIVERSAL_PLANES,.value=1};
    if(xioctl(card,DRM_IOCTL_SET_CLIENT_CAP,&cap)<0)return -1;
    cap.capability=DRM_CLIENT_CAP_ATOMIC;
    if(xioctl(card,DRM_IOCTL_SET_CLIENT_CAP,&cap)<0||select_pipe(card,&s)<0||
       s.format!=DRM_FORMAT_ABGR8888)return -1;
    return 0;
}
int flame_present(int fd,uint32_t pitch,int acquire){
    if(acquire>=0 && fence_done(acquire))return -1;
    struct drm_prime_handle ph={.fd=fd};
    if(xioctl(card,DRM_IOCTL_PRIME_FD_TO_HANDLE,&ph)<0)return -1;
    struct drm_mode_fb_cmd2 fb={.width=WIDTH,.height=HEIGHT,.pixel_format=s.format,
        .handles={ph.handle},.pitches={pitch}};
    int rc=xioctl(card,DRM_IOCTL_MODE_ADDFB2,&fb);
    struct drm_gem_close gc={.handle=ph.handle};
    xioctl(card,DRM_IOCTL_GEM_CLOSE,&gc);
    if(rc<0)return -1;
    int32_t fence=-1;
    if(atom(card,&s,fb.fb_id,DRM_MODE_ATOMIC_TEST_ONLY,NULL)<0||
       atom(card,&s,fb.fb_id,0,&fence)<0){
        xioctl(card,DRM_IOCTL_MODE_RMFB,&fb.fb_id);
        if(fence>=0)close(fence);
        return -1;
    }
    if(current)xioctl(card,DRM_IOCTL_MODE_RMFB,&current);
    current=fb.fb_id;
    return fence;
}
