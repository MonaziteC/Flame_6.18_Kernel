// SPDX-License-Identifier: GPL-2.0-only
// Flame bring-up witness: existing simpledrm CRTC + fresh, unprotected MSM BOs.
#define _GNU_SOURCE
#include <drm/drm.h>
#include <drm/drm_fourcc.h>
#ifdef FLAME_GBM
#include <gbm.h>
static struct gbm_device *device;
#else
#include <drm/msm_drm.h>
#endif
#include <errno.h>
#include <fcntl.h>
#include <inttypes.h>
#include <linux/dma-buf.h>
#include <linux/sync_file.h>
#include <poll.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <sys/sysmacros.h>
#include <time.h>
#include <unistd.h>

#define MAX_IDS 64
#define WIDTH 1080u
#define HEIGHT 2280u
#define ALIGN(v, a) (((v) + ((a) - 1)) & ~((a) - 1))
#define PTR(p) ((__u64)(uintptr_t)(p))

static int xioctl(int fd, unsigned long n, void *p) {
    int rc;
    do { rc = ioctl(fd, n, p); } while (rc < 0 && errno == EINTR);
    return rc;
}

struct prop { const char *name; uint32_t id; uint64_t old; };
struct pipe {
    uint32_t connector, crtc, plane;
    uint32_t format, pitch;
    struct prop conn[1], c[3], p[11];
};
struct buf {
    uint32_t source, imported, fb;
    int primefd;
#ifdef FLAME_GBM
    struct gbm_bo *bo;
#endif
};

static int getprops(int fd, uint32_t obj, uint32_t type,
                    struct prop *want, size_t n) {
    uint32_t ids[MAX_IDS];
    uint64_t values[MAX_IDS];
    struct drm_mode_obj_get_properties p = {
        .obj_id = obj, .obj_type = type, .count_props = MAX_IDS,
        .props_ptr = PTR(ids), .prop_values_ptr = PTR(values),
    };
    if (xioctl(fd, DRM_IOCTL_MODE_OBJ_GETPROPERTIES, &p) < 0)
        return -1;
    if (p.count_props > MAX_IDS) { errno = EOVERFLOW; return -1; }
    for (uint32_t i = 0; i < p.count_props; i++) {
        struct drm_mode_get_property d = {.prop_id = ids[i]};
        if (xioctl(fd, DRM_IOCTL_MODE_GETPROPERTY, &d) < 0)
            return -1;
        for (size_t j = 0; j < n; j++)
            if (strncmp(want[j].name, d.name, sizeof(d.name)) == 0) {
                want[j].id = ids[i]; want[j].old = values[i];
            }
    }
    for (size_t j = 0; j < n; j++)
        if (!want[j].id) {
            fprintf(stderr, "object %" PRIu32 " missing %s\n", obj, want[j].name);
            errno = ENOTSUP; return -1;
        }
    return 0;
}

static int checked_name(int fd, const char *want) {
    char name[64] = {0};
    struct drm_version d = {.name = name, .name_len = sizeof(name)-1};
    if (xioctl(fd, DRM_IOCTL_VERSION, &d) < 0) return -1;
    if (strcmp(name,want) != 0) {
        fprintf(stderr, "wrong DRM driver: expected %s, got %s\n",want,name);
        errno = ENODEV; return -1;
    }
    return 0;
}

static int need_cap(int fd, uint64_t cap, uint64_t mask) {
    struct drm_get_cap c = {.capability = cap};
    if (xioctl(fd, DRM_IOCTL_GET_CAP, &c) < 0) return -1;
    if ((c.value & mask) != mask) { errno = ENOTSUP; return -1; }
    return 0;
}

static int select_pipe(int fd, struct pipe *s) {
    uint32_t connectors[MAX_IDS], planes[MAX_IDS], crtcs[MAX_IDS];
    struct drm_mode_card_res r = {
        .connector_id_ptr=PTR(connectors), .count_connectors=MAX_IDS,
        .crtc_id_ptr=PTR(crtcs), .count_crtcs=MAX_IDS,
    };
    struct drm_mode_get_plane_res q = {.plane_id_ptr=PTR(planes), .count_planes=MAX_IDS};
    if (xioctl(fd, DRM_IOCTL_MODE_GETRESOURCES, &r) < 0 ||
        xioctl(fd, DRM_IOCTL_MODE_GETPLANERESOURCES, &q) < 0) return -1;
    if (r.count_connectors != 1 || r.count_crtcs != 1 || q.count_planes > MAX_IDS) {
        errno=ENOTSUP; return -1;
    }
    s->connector = connectors[0];
    s->crtc = crtcs[0];
    if (getprops(fd,s->connector,DRM_MODE_OBJECT_CONNECTOR,s->conn,1) < 0 ||
        getprops(fd,s->crtc,DRM_MODE_OBJECT_CRTC,s->c,3) < 0)
        return -1;
    if (s->conn[0].old != s->crtc || s->c[0].old != 1 || !s->c[1].old) {
        fprintf(stderr,"simpledrm has no active CRTC/panel route; witness will not modeset it\n");
        errno=ENODEV; return -1;
    }
    struct drm_mode_crtc c = {.crtc_id=s->crtc};
    if (xioctl(fd,DRM_IOCTL_MODE_GETCRTC,&c) < 0) return -1;
    if (!c.mode_valid || c.mode.hdisplay != WIDTH || c.mode.vdisplay != HEIGHT) {
        fprintf(stderr,"expected active Flame mode %ux%u\n",WIDTH,HEIGHT);
        errno=ENOTSUP; return -1;
    }
    static const uint32_t preference[] = {
        DRM_FORMAT_ABGR8888, DRM_FORMAT_XRGB8888
    };
    for (uint32_t i=0; i<q.count_planes; i++) {
        struct prop type = {.name="type"};
        if (getprops(fd,planes[i],DRM_MODE_OBJECT_PLANE,&type,1)<0) return -1;
        if (type.old != 1) continue; // DRM_PLANE_TYPE_PRIMARY
        uint32_t formats[MAX_IDS];
        struct drm_mode_get_plane p = {
            .plane_id=planes[i], .count_format_types=MAX_IDS, .format_type_ptr=PTR(formats)
        };
        if (xioctl(fd,DRM_IOCTL_MODE_GETPLANE,&p)<0) return -1;
        if (p.count_format_types > MAX_IDS || p.crtc_id != s->crtc || !p.fb_id) {
            errno=ENOTSUP; return -1;
        }
        for (size_t j=0; j<sizeof(preference)/sizeof(preference[0]) && !s->format; j++)
            for (uint32_t m=0; m<p.count_format_types; m++)
                if (formats[m] == preference[j]) s->format=preference[j];
        if (!s->format) { errno=ENOTSUP; return -1; }
        s->plane=planes[i];
        return getprops(fd,s->plane,DRM_MODE_OBJECT_PLANE,s->p,11);
    }
    errno=ENOENT; return -1;
}

static int prepare_buffer(int src, int kms, struct pipe *s, struct buf *b, unsigned phase) {
#ifdef FLAME_GBM
    const uint64_t linear=DRM_FORMAT_MOD_LINEAR;
    if (!device && !(device=gbm_create_device(src))) return -1;
    if (s->format!=DRM_FORMAT_ABGR8888) { errno=ENOTSUP; return -1; }
    b->bo=gbm_bo_create_with_modifiers(device,WIDTH,HEIGHT,s->format,&linear,1);
    if (!b->bo) return -1;
    uint32_t stride=gbm_bo_get_stride(b->bo);
    if (gbm_bo_get_plane_count(b->bo)!=1 || gbm_bo_get_offset(b->bo,0)!=0 ||
        gbm_bo_get_modifier(b->bo)!=linear || stride<WIDTH*4 || stride%4 ||
        stride>UINT32_MAX/HEIGHT || (phase && s->pitch!=stride)) {
        errno=EINVAL; return -1;
    }
    s->pitch=stride;
    b->primefd=gbm_bo_get_fd(b->bo);
    if (b->primefd<0) return -1;
    const size_t bytes=(size_t)stride*HEIGHT;
    off_t length=lseek(b->primefd,0,SEEK_END);
    if (length<0 || lseek(b->primefd,0,SEEK_SET)<0) return -1;
    if ((uint64_t)length<bytes) { errno=EINVAL; return -1; }
    struct drm_prime_handle prime={.fd=b->primefd};
#else
    struct drm_msm_gem_new n = {
        .size=(uint64_t)s->pitch * ALIGN(HEIGHT,64), .flags=MSM_BO_WC | MSM_BO_SCANOUT
    };
    if (xioctl(src,DRM_IOCTL_MSM_GEM_NEW,&n)<0) return -1;
    b->source = n.handle;
    struct drm_prime_handle prime = {.handle=n.handle, .flags=DRM_CLOEXEC|DRM_RDWR, .fd=-1};
    if (xioctl(src,DRM_IOCTL_PRIME_HANDLE_TO_FD,&prime)<0) return -1;
    b->primefd=prime.fd;
    const size_t bytes=n.size;
#endif
    const uint32_t warm = s->format==DRM_FORMAT_ABGR8888 ? 0xff3060e0u : 0xffe06030u;
    const uint32_t cool = s->format==DRM_FORMAT_ABGR8888 ? 0xffdda020u : 0xff20a0ddu;
    uint32_t *pixels=mmap(NULL,bytes,PROT_READ|PROT_WRITE,MAP_SHARED,prime.fd,0);
    if (pixels==MAP_FAILED) return -1;
    struct dma_buf_sync sync={.flags=DMA_BUF_SYNC_START|DMA_BUF_SYNC_WRITE};
    if (xioctl(prime.fd,DMA_BUF_IOCTL_SYNC,&sync)<0) {
        int saved=errno; munmap(pixels,bytes); errno=saved; return -1;
    }
    for (uint32_t y=0;y<HEIGHT;y++)
        for (uint32_t x=0;x<WIDTH;x++)
            pixels[y*(s->pitch/4)+x]=((x/90+y/95+phase)&1)?warm:cool;
    sync.flags=DMA_BUF_SYNC_END|DMA_BUF_SYNC_WRITE;
    int rc=xioctl(prime.fd,DMA_BUF_IOCTL_SYNC,&sync);
    int saved=errno;
    if (munmap(pixels,bytes)<0 && rc==0) { rc=-1; saved=errno; }
    if (rc<0) { errno=saved; return -1; }
    prime = (struct drm_prime_handle){.fd=b->primefd};
    if (xioctl(kms,DRM_IOCTL_PRIME_FD_TO_HANDLE,&prime)<0) return -1;
    b->imported=prime.handle;
    struct drm_mode_fb_cmd2 fb={
        .width=WIDTH,.height=HEIGHT,.pixel_format=s->format,
        .handles={b->imported},.pitches={s->pitch}
    };
    if (xioctl(kms,DRM_IOCTL_MODE_ADDFB2,&fb)<0) return -1;
    b->fb=fb.fb_id;
    return 0;
}

static int atom(int fd, const struct pipe *s, uint32_t fb, uint32_t flags, int32_t *fence) {
    uint32_t object=s->plane, count=10, ids[11];
    uint64_t values[11];
    const uint64_t frame[]={s->crtc,fb,0,0,WIDTH,HEIGHT,0,0,WIDTH<<16,HEIGHT<<16};
    for (size_t i=0;i<10;i++) {
        ids[i]=s->p[i].id;
        values[i]=fb?frame[i]:s->p[i].old;
    }
    uint32_t objs[]={object,s->crtc}, counts[]={count,1};
    if (fence) {
        ids[10]=s->c[2].id; values[10]=PTR(fence);
    }
    struct drm_mode_atomic atomic={
        .flags=flags,.count_objs=fence?2:1,.objs_ptr=PTR(objs),
        .count_props_ptr=PTR(counts),.props_ptr=PTR(ids),.prop_values_ptr=PTR(values)
    };
    return xioctl(fd,DRM_IOCTL_MODE_ATOMIC,&atomic);
}

static int fence_done(int fd) {
    if (fd<0) { errno=EBADFD; return -1; }
    struct pollfd p={.fd=fd,.events=POLLIN};
    int rc=poll(&p,1,3000);
    if (rc!=1 || !(p.revents&POLLIN)) { if(rc==0) errno=ETIMEDOUT; else if(rc>0) errno=EIO; return -1; }
    struct sync_file_info info={0};
    if (xioctl(fd,SYNC_IOC_FILE_INFO,&info)<0) return -1;
    if (info.status!=1 || !info.num_fences) { errno=EIO; return -1; }
    return 0;
}

static void free_buf(int src, int kms, struct buf *b) {
    if (b->fb) xioctl(kms,DRM_IOCTL_MODE_RMFB,&b->fb);
    if (b->imported) {
        struct drm_gem_close p={.handle=b->imported}; xioctl(kms,DRM_IOCTL_GEM_CLOSE,&p);
    }
    if (b->primefd>=0) close(b->primefd);
#ifdef FLAME_GBM
    if (b->bo) gbm_bo_destroy(b->bo);
#endif
    if (b->source) {
        struct drm_gem_close p={.handle=b->source}; xioctl(src,DRM_IOCTL_GEM_CLOSE,&p);
    }
}

static int dev(const char *path, bool render) {
    int fd=open(path,O_RDWR|O_CLOEXEC|O_NOFOLLOW);
    if (fd<0) return -1;
    struct stat st;
    if (fstat(fd,&st)<0 || !S_ISCHR(st.st_mode) || major(st.st_rdev)!=226 ||
        (render ? minor(st.st_rdev)<128 || minor(st.st_rdev)>=192 : minor(st.st_rdev)>=64)) {
        close(fd); errno=ENODEV; return -1;
    }
    return fd;
}

int main(int argc, char **argv) {
    if ((argc!=3 && argc!=4) || (argc==4 && strcmp(argv[3],"--present")!=0)) {
        fprintf(stderr,"usage: %s MSM_RENDER_NODE SIMPLEDRM_CARD_NODE [--present]\n"
                       "Default: fresh unprotected buffers and TEST_ONLY. --present briefly changes physical output.\n",argv[0]);
        return 2;
    }
    int src=-1,kms=-1,ret=1;
    bool touched=false;
    const char *error="open selected DRM nodes";
    struct buf b[2]={{.primefd=-1},{.primefd=-1}};
    struct pipe s={
        .pitch=ALIGN(WIDTH,64)*4,
        .conn={{.name="CRTC_ID"}},
        .c={{.name="ACTIVE"},{.name="MODE_ID"},{.name="OUT_FENCE_PTR"}},
        .p={{.name="CRTC_ID"},{.name="FB_ID"},{.name="CRTC_X"},{.name="CRTC_Y"},
            {.name="CRTC_W"},{.name="CRTC_H"},{.name="SRC_X"},{.name="SRC_Y"},
            {.name="SRC_W"},{.name="SRC_H"},{.name="IN_FENCE_FD"}},
    };
    if ((src=dev(argv[1],true))<0 || (kms=dev(argv[2],false))<0) goto out;
    error="check exact DRM drivers and PRIME directions";
    if (checked_name(src,"msm")<0 || checked_name(kms,"simpledrm")<0 ||
        need_cap(src,DRM_CAP_PRIME,DRM_PRIME_CAP_EXPORT)<0 ||
        need_cap(kms,DRM_CAP_PRIME,DRM_PRIME_CAP_IMPORT)<0) goto out;
    struct drm_set_client_cap cap={.capability=DRM_CLIENT_CAP_UNIVERSAL_PLANES,.value=1};
    error="enable universal planes and atomic KMS";
    if (xioctl(kms,DRM_IOCTL_SET_CLIENT_CAP,&cap)<0) goto out;
    cap.capability=DRM_CLIENT_CAP_ATOMIC;
    if (xioctl(kms,DRM_IOCTL_SET_CLIENT_CAP,&cap)<0) goto out;
    error="find already active simpledrm route and required CRTC/plane properties";
    if (select_pipe(kms,&s)<0) goto out;
    for (unsigned i=0;i<2;i++) {
        error="allocate fresh MSM linear buffer, mmap/write, export, import, ADDFB2";
        if (prepare_buffer(src,kms,&s,&b[i],i)<0) goto out;
        error="atomic TEST_ONLY (requires available DRM master; no output was changed)";
        if (atom(kms,&s,b[i].fb,DRM_MODE_ATOMIC_TEST_ONLY,NULL)<0) goto out;
    }
    printf("TEST_ONLY passed twice: MSM -> simpledrm PRIME, linear 0x%08" PRIx32
           " pitch=%" PRIu32 "; IN_FENCE_FD present but no GPU producer fence tested; "
           "no physical presentation yet\n",s.format,s.pitch);
    if (s.format!=DRM_FORMAT_ABGR8888)
        puts("XRGB fallback only: this does not qualify Android's RGBA_8888 client target");
    if (argc==4) {
        for (unsigned i=0;i<2;i++) {
            int32_t fd=-1;
            error="atomic NONBLOCK present";
            if (atom(kms,&s,b[i].fb,DRM_MODE_ATOMIC_NONBLOCK,&fd)<0) {
                if(fd>=0) close(fd);
                goto out;
            }
            touched=true;
            error="real CRTC OUT_FENCE_PTR returned a signaled sync_file";
            int rc=fence_done(fd), saved=errno;
            if(fd>=0) close(fd);
            if(rc<0) { errno=saved; goto out; }
            struct timespec t={.tv_sec=0,.tv_nsec=200000000};
            nanosleep(&t,NULL);
        }
        puts("Two atomic commits returned real signaled sync_files; physical pixels and Android remain unverified");
    }
    ret=0;
out:
    if (ret) perror(error);
    if (touched && atom(kms,&s,0,0,NULL)<0) {
        perror("restore original plane");
        ret=1;
    }
    for (unsigned i=0;i<2;i++) free_buf(src,kms,&b[i]);
#ifdef FLAME_GBM
    if (device) gbm_device_destroy(device);
#endif
    if (src>=0) close(src);
    if (kms>=0) close(kms);
    return ret;
}
