// SPDX-License-Identifier: GPL-2.0-only
/* Internal x86 QEMU initramfs only. Never use this as a phone or AOSP init. */
#define _GNU_SOURCE
#ifndef FLAME_ARM64_VM
#include <cpuid.h>
#endif
#include <drm/vgem_drm.h>
#include <sys/mount.h>
#include <sys/reboot.h>
#define main unused_flame_msm_witness_main
#include "kms_witness.c"
#undef main

#ifdef FLAME_ARM64_VM
#include <gbm.h>
static struct gbm_device *allocator;
#endif
#define NOBJ 3
#define NPLANE_PROPS 11
struct guest_pipe {
    uint32_t conn, crtc, plane, mode;
    uint32_t w,h;
    struct prop cp[1], crt[3], pp[NPLANE_PROPS];
};
struct guest_buf { uint32_t local, imported, fb, pitch; int prime; };

static int find_node(const char *want,bool render) {
    for (int i=0;i<32;i++) {
        char path[64];
        snprintf(path,sizeof(path),render?"/dev/dri/renderD%d":"/dev/dri/card%d",
                 i+(render?128:0));
        int d=dev(path,render);
        if (d<0) continue;
        if (checked_name(d,want)==0) {
            printf("KMS_BENCH_NODE %s driver=%s\n",path,want);
            return d;
        }
        close(d);
    }
    errno=ENODEV;
    return -1;
}

static int init_kms(int fd, struct guest_pipe *d) {
    struct drm_set_client_cap cap={.capability=DRM_CLIENT_CAP_UNIVERSAL_PLANES,.value=1};
    if(xioctl(fd,DRM_IOCTL_SET_CLIENT_CAP,&cap)<0) return -1;
    cap.capability=DRM_CLIENT_CAP_ATOMIC;
    if(xioctl(fd,DRM_IOCTL_SET_CLIENT_CAP,&cap)<0) return -1;

    uint32_t connectors[MAX_IDS], crtcs[MAX_IDS], planes[MAX_IDS];
    struct drm_mode_card_res r={
        .connector_id_ptr=PTR(connectors),.count_connectors=MAX_IDS,
        .crtc_id_ptr=PTR(crtcs),.count_crtcs=MAX_IDS,
    };
    struct drm_mode_get_plane_res p={.plane_id_ptr=PTR(planes),.count_planes=MAX_IDS};
    if (xioctl(fd,DRM_IOCTL_MODE_GETRESOURCES,&r)<0 ||
        xioctl(fd,DRM_IOCTL_MODE_GETPLANERESOURCES,&p)<0) return -1;
    if (r.count_connectors!=1 || r.count_crtcs!=1 || p.count_planes!=1) {
        errno=ENOTSUP; return -1;
    }
    d->conn=connectors[0]; d->crtc=crtcs[0]; d->plane=planes[0];
    struct drm_mode_modeinfo modes[MAX_IDS];
    /* Like drmModeGetConnector(): the first call requests a forced probe. */
    struct drm_mode_get_connector g={.connector_id=d->conn};
    if (xioctl(fd,DRM_IOCTL_MODE_GETCONNECTOR,&g)<0) return -1;
    g=(struct drm_mode_get_connector){.connector_id=d->conn,.modes_ptr=PTR(modes),
                                      .count_modes=MAX_IDS};
    if (xioctl(fd,DRM_IOCTL_MODE_GETCONNECTOR,&g)<0) return -1;
    if (g.count_modes<1 || g.count_modes>MAX_IDS || g.connection!=1) {
        errno=ENODEV; return -1;
    }
    d->w=modes[0].hdisplay; d->h=modes[0].vdisplay;
    if (d->w<320||d->h<200||d->w>1920||d->h>2400) {errno=EOVERFLOW; return -1;}
    struct drm_mode_create_blob b = {.data=PTR(&modes[0]),.length=sizeof(modes[0])};
    if(xioctl(fd,DRM_IOCTL_MODE_CREATEPROPBLOB,&b)<0) return -1;
    d->mode=b.blob_id;
    uint32_t formats[MAX_IDS];
    struct drm_mode_get_plane pl={.plane_id=d->plane,.count_format_types=MAX_IDS,
                                    .format_type_ptr=PTR(formats)};
    if(xioctl(fd,DRM_IOCTL_MODE_GETPLANE,&pl)<0) return -1;
    if(pl.count_format_types>MAX_IDS) {errno=EOVERFLOW; return -1;}
    bool abgr=false;
    for (size_t i=0;i<pl.count_format_types;i++) abgr |= formats[i]==DRM_FORMAT_ABGR8888;
    if(!abgr) {
        fprintf(stderr,"bench simpledrm primary plane does not advertise ABGR8888\n");
        errno=ENOTSUP; return -1;
    }
    return getprops(fd,d->conn,DRM_MODE_OBJECT_CONNECTOR,d->cp,1) ||
           getprops(fd,d->crtc,DRM_MODE_OBJECT_CRTC,d->crt,3) ||
           getprops(fd,d->plane,DRM_MODE_OBJECT_PLANE,d->pp,NPLANE_PROPS)
           ? -1 : 0;
}

static int add_fb(int dst, const struct guest_pipe *d, struct guest_buf *b, bool nonlinear) {
    struct drm_mode_fb_cmd2 fb={.width=d->w,.height=d->h,
        .pixel_format=DRM_FORMAT_ABGR8888,.handles={b->imported},.pitches={b->pitch}};
    if (nonlinear) {
        fb.flags=DRM_MODE_FB_MODIFIERS;
        fb.modifier[0]=DRM_FORMAT_MOD_QCOM_COMPRESSED;
    }
    int rc=xioctl(dst,DRM_IOCTL_MODE_ADDFB2,&fb);
    if(rc==0) b->fb=fb.fb_id;
    return rc;
}

static int import(int src, int dst, const struct guest_pipe *d, struct guest_buf *b, uint32_t color) {
#ifdef FLAME_ARM64_VM
    if (!allocator) allocator = gbm_create_device(src);
    if (!allocator) { errno=ENODEV; return -1; }
    uint64_t linear = DRM_FORMAT_MOD_LINEAR;
    struct gbm_bo *bo = gbm_bo_create_with_modifiers(allocator,d->w,d->h,DRM_FORMAT_ABGR8888,&linear,1);
    if (!bo || gbm_bo_get_modifier(bo)!=linear || gbm_bo_get_plane_count(bo)!=1 ||
        gbm_bo_get_offset(bo,0)!=0) {errno=EINVAL; return -1;}
    b->local=gbm_bo_get_handle(bo).u32;
    b->pitch=gbm_bo_get_stride(bo);
    b->prime=gbm_bo_get_fd(bo);
    if(b->prime<0 || b->pitch<d->w*4 || b->pitch%4 || b->pitch>UINT32_MAX/d->h) return -1;
    uint64_t size=(uint64_t)b->pitch*d->h;
    if(lseek(b->prime,0,SEEK_END)<(off_t)size || lseek(b->prime,0,SEEK_SET)<0) return -1;
    printf("MINIGBM_VGEM_LINEAR pitch=%u bytes=%llu\n", b->pitch,(unsigned long long)size);
    extern int mapper_frame(int,uint32_t,uint32_t,uint32_t,uint32_t);
    if(mapper_frame(b->prime,d->w,d->h,b->pitch,color)) return -1;
    struct drm_prime_handle h;
#else
    struct drm_mode_create_dumb m={.width=d->w,.height=d->h,.bpp=32};
    if(xioctl(src,DRM_IOCTL_MODE_CREATE_DUMB,&m)<0) return -1;
    b->local=m.handle; b->pitch=m.pitch;
    struct drm_prime_handle h={.handle=m.handle,.flags=DRM_CLOEXEC|DRM_RDWR,.fd=-1};
    if(xioctl(src,DRM_IOCTL_PRIME_HANDLE_TO_FD,&h)<0) return -1;
    b->prime=h.fd;
    uint64_t size=m.size;
    uint32_t *mem=mmap(NULL,size,PROT_READ|PROT_WRITE,MAP_SHARED,b->prime,0);
    if(mem==MAP_FAILED) return -1;
    struct dma_buf_sync sync={.flags=DMA_BUF_SYNC_START|DMA_BUF_SYNC_WRITE};
    if(xioctl(b->prime,DMA_BUF_IOCTL_SYNC,&sync)<0) return -1;
    for (uint32_t y=0;y<d->h;y++)
        for (uint32_t x=0;x<d->w;x++)
            mem[y*(b->pitch/4)+x]=color;
    sync.flags=DMA_BUF_SYNC_END|DMA_BUF_SYNC_WRITE;
    if(xioctl(b->prime,DMA_BUF_IOCTL_SYNC,&sync)<0 || munmap(mem,size)<0) return -1;
#endif
    h=(struct drm_prime_handle){.fd=b->prime};
    if(xioctl(dst,DRM_IOCTL_PRIME_FD_TO_HANDLE,&h)<0) return -1;
    b->imported=h.handle;
    return add_fb(dst,d,b,false);
}

static int present(int dst,const struct guest_pipe *d,uint32_t fb,uint32_t flags,int acquire,int32_t *fence) {
    uint32_t objs[NOBJ]={d->conn,d->crtc,d->plane}, counts[NOBJ]={1,2,NPLANE_PROPS};
    uint32_t ids[1+3+NPLANE_PROPS]={d->cp[0].id,d->crt[0].id,d->crt[1].id};
    uint64_t vals[1+3+NPLANE_PROPS]={d->crtc,1,d->mode};
    size_t off=3;
    if(fence) {
        ids[off]=d->crt[2].id; vals[off++]=PTR(fence); counts[1]++;
    }
    const uint64_t frame[NPLANE_PROPS]={d->crtc,fb,0,0,d->w,d->h,0,0,
        (uint64_t)d->w<<16,(uint64_t)d->h<<16,(uint64_t)(int64_t)acquire};
    for (size_t i=0;i<NPLANE_PROPS;i++) {ids[off+i]=d->pp[i].id; vals[off+i]=frame[i];}
    struct drm_mode_atomic a={.flags=flags,.count_objs=NOBJ,.objs_ptr=PTR(objs),
        .count_props_ptr=PTR(counts),.props_ptr=PTR(ids),.prop_values_ptr=PTR(vals)};
    return xioctl(dst,DRM_IOCTL_MODE_ATOMIC,&a);
}

static int is_unsignaled(int f,int ms) {
    struct pollfd p={.fd=f,.events=POLLIN};
    struct sync_file_info i={0};
    return f>=0 && poll(&p,1,ms)==0 && xioctl(f,SYNC_IOC_FILE_INFO,&i)==0 &&
           i.num_fences>0 && i.status==0;
}

static void checkpoint(const char *text) {
    puts(text); fflush(stdout);
}

#ifdef FLAME_ARM64_VM
int flame_kms_vm(void) {
    if(getpid()!=1) return 2;
#else
int main(void) {
    /* Do not allow this init to run on a physical computer or phone. */
    unsigned int a,b,c,d;
    __cpuid(0x40000000,a,b,c,d);
    (void)a;
    const unsigned int signature[]={b,c,d};
    if (getpid()!=1 || memcmp(signature,"TCGTCGTCGTCG",12)!=0) {
        fputs("Only QEMU TCG guest PID1 is supported\n",stderr); return 2;
    }
#endif
    setvbuf(stdout,NULL,_IOLBF,0);
    const char *error="mount devtmpfs";
#ifndef FLAME_ARM64_VM
    if(mount("devtmpfs","/dev","devtmpfs",0,NULL)<0) goto fail;
#endif
    struct guest_pipe scan={
      .cp={{.name="CRTC_ID"}}, .crt={{.name="ACTIVE"},{.name="MODE_ID"},{.name="OUT_FENCE_PTR"}},
      .pp={{.name="CRTC_ID"},{.name="FB_ID"},{.name="CRTC_X"},{.name="CRTC_Y"},
            {.name="CRTC_W"},{.name="CRTC_H"},{.name="SRC_X"},{.name="SRC_Y"},
            {.name="SRC_W"},{.name="SRC_H"},{.name="IN_FENCE_FD"}},
    };
    error="find real guest VGEM and simpledrm";
    int src=find_node("vgem",true), dst=find_node("simpledrm",false);
    if(src<0||dst<0 ||
       need_cap(src,DRM_CAP_PRIME,DRM_PRIME_CAP_EXPORT)<0 ||
       need_cap(dst,DRM_CAP_PRIME,DRM_PRIME_CAP_IMPORT)<0) goto fail;
    error="simpledrm KMS properties";
    if(init_kms(dst,&scan)<0) goto fail;
    printf("KMS_BENCH_DEVICE vgem -> simpledrm mode=%ux%u\n",scan.w,scan.h);
    struct guest_buf red={0},blue={0};
    error="unprotected PRIME export -> import -> linear ABGR ADDFB2";
    if(import(src,dst,&scan,&red,0xff3060e0u)<0 ||
       import(src,dst,&scan,&blue,0xffdda020u)<0) goto fail;
    error="projection TEST_ONLY";
    if(present(dst,&scan,red.fb,DRM_MODE_ATOMIC_TEST_ONLY|DRM_MODE_ATOMIC_ALLOW_MODESET,-1,NULL)<0)
        goto fail;

    struct guest_buf tiled=red;
    if(add_fb(dst,&scan,&tiled,true)==0) {
        int rc=present(dst,&scan,tiled.fb,DRM_MODE_ATOMIC_TEST_ONLY|DRM_MODE_ATOMIC_ALLOW_MODESET,-1,NULL);
        int saved=errno;
        xioctl(dst,DRM_IOCTL_MODE_RMFB,&tiled.fb);
        error="linear-only plane incorrectly accepted compressed modifier";
        if(rc==0) {errno=EIO; goto fail;}
        if(saved!=EINVAL && saved!=EOPNOTSUPP) {errno=saved; goto fail;}
        checkpoint("KMS_BENCH_NONLINEAR rejected_at=atomic_check");
    } else {
        error="unexpected failure in compressed negative test";
        if(errno!=EINVAL && errno!=EOPNOTSUPP) goto fail;
        checkpoint("KMS_BENCH_NONLINEAR rejected_at=addfb2");
    }

    error="first atomic modeset and OUT_FENCE";
    int32_t out=-1;
    if(present(dst,&scan,red.fb,DRM_MODE_ATOMIC_ALLOW_MODESET,-1,&out)<0 ||
       fence_done(out)<0) goto fail;
    close(out);
    checkpoint("KMS_BENCH_BEFORE_ACQUIRE");

    struct drm_vgem_fence_attach f={.handle=blue.local,.flags=VGEM_FENCE_WRITE};
    struct dma_buf_export_sync_file exp={.flags=DMA_BUF_SYNC_READ,.fd=-1};
    error="real VGEM reservation WRITE fence -> dma-buf sync_file";
    if(xioctl(src,DRM_IOCTL_VGEM_FENCE_ATTACH,&f)<0 ||
       xioctl(blue.prime,DMA_BUF_IOCTL_EXPORT_SYNC_FILE,&exp)<0 ||
       !is_unsignaled(exp.fd,0)) { if(!errno)errno=EIO; goto fail; }

    error="atomic NONBLOCK with unsignaled IN_FENCE_FD";
    out=-1;
    if(present(dst,&scan,blue.fb,DRM_MODE_ATOMIC_NONBLOCK,exp.fd,&out)<0) goto fail;
    error="OUT_FENCE must stay unsignaled until the acquire fence";
    if(!is_unsignaled(out,250)) {errno=EIO; goto fail;}
    checkpoint("KMS_BENCH_PENDING_ACQUIRE");

    /* Allow the QMP controller to sample the unchanged emulated scanout. */
    sleep(2);
    if(!is_unsignaled(out,0) || !is_unsignaled(exp.fd,0)) {errno=EIO; goto fail;}
    struct drm_vgem_fence_signal sig={.fence=f.out_fence};
    error="signal the real VGEM fence; require out-fence completion";
    if (xioctl(src,DRM_IOCTL_VGEM_FENCE_SIGNAL,&sig)<0 ||
        fence_done(exp.fd)<0 || fence_done(out)<0) goto fail;
#ifdef FLAME_ARM64_VM
    extern int check_scanout(int,int,int,unsigned,int);
    error="Composer KMS client-target reimport and two fenced commits";
    if(red.pitch!=blue.pitch || check_scanout(dst,red.prime,blue.prime,blue.pitch,out))goto fail;
    checkpoint("FLAME_COMPOSER_KMS_PASS");
#endif
    close(exp.fd); close(out);
    checkpoint("KMS_BENCH_PRESENT_COMPLETE");
    sleep(4);
    checkpoint("KMS_BENCH_GUEST_PASS");
    reboot(RB_AUTOBOOT);
    return 0;
fail:
    perror(error);
    checkpoint("KMS_BENCH_GUEST_FAIL");
    reboot(RB_AUTOBOOT);
    return 1;
}
