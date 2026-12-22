// SPDX-License-Identifier: GPL-2.0-only
// Offline preflight using the active-pipe checks in research/graphics/kms_witness.c.
// Fresh DMA heap buffer only. Temporary primary plane only. No mode changes.
#define _GNU_SOURCE
#include <drm.h>
#include <drm_fourcc.h>
#include <linux/dma-heap.h>
#include <sys/prctl.h>
#include <signal.h>
#include <sys/wait.h>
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

            errno = ENOTSUP; return -1;
        }
    return 0;
}

static int checked_name(int fd, const char *want) {
    char name[64] = {0};
    struct drm_version d = {.name = name, .name_len = sizeof(name)-1};
    if (xioctl(fd, DRM_IOCTL_VERSION, &d) < 0) return -1;
    if (strcmp(name,want) != 0) {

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

        errno=ENODEV; return -1;
    }
    struct drm_mode_crtc c = {.crtc_id=s->crtc};
    if (xioctl(fd,DRM_IOCTL_MODE_GETCRTC,&c) < 0) return -1;
    if (!c.mode_valid || c.mode.hdisplay != WIDTH || c.mode.vdisplay != HEIGHT) {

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


static void report(int fd,unsigned int step,int err,unsigned int format) {
    if(fd>=0)dprintf(fd,"<5>FL28KMS %u %u %u\n",step,err<0||err>4095?EIO:err,format);
}

static int paint(int fd, size_t bytes, const struct pipe *s) {
    uint32_t *pixels=mmap(NULL,bytes,PROT_READ|PROT_WRITE,MAP_SHARED,fd,0);
    if(pixels==MAP_FAILED)return -1;
    struct dma_buf_sync sync={.flags=DMA_BUF_SYNC_START|DMA_BUF_SYNC_WRITE};
    int rc=xioctl(fd,DMA_BUF_IOCTL_SYNC,&sync);
    if(!rc){
        static const uint32_t bars[]={0xff0000ffu,0xff00ff00u,0xffff0000u};
        for(unsigned y=0;y<HEIGHT;y++){
            uint32_t *row=pixels+(size_t)y*(s->pitch/4);
            for(unsigned x=0;x<WIDTH;x++)
                row[x]=y<HEIGHT/10 ? 0xffffffffu : y>=9*HEIGHT/10 ? 0xff101010u :
                       bars[x/(WIDTH/3)];
        }
        sync.flags=DMA_BUF_SYNC_END|DMA_BUF_SYNC_WRITE;
        rc=xioctl(fd,DMA_BUF_IOCTL_SYNC,&sync);
    }
    int saved=errno;
    if(munmap(pixels,bytes)<0 && !rc)return -1;
    errno=saved;
    return rc;
}

static int completed(int fd) {
    if(fd<0)return ENODATA;
    struct pollfd p={.fd=fd,.events=POLLIN};
    int rc=poll(&p,1,350);
    if(rc<0)return errno;
    if(!rc)return ETIMEDOUT;
    struct sync_file_info info={0};
    if(xioctl(fd,SYNC_IOC_FILE_INFO,&info)<0)return errno;
    return info.status>0 ? 0 : EIO;
}

/* Run only on the active simpledrm plane, before starting Android. */
static void present(int logfd,int kms,const struct pipe *s,uint32_t fb,int dma,size_t bytes){
    int32_t fence=-1;
    unsigned stage=1;
    int err=0,restore=0;
    if(s->format!=DRM_FORMAT_ABGR8888 || !s->p[1].old){err=ENOTSUP;goto done;}
    if(atom(kms,s,0,DRM_MODE_ATOMIC_TEST_ONLY,NULL)<0){err=errno;goto done;}
    stage=2;
    if(paint(dma,bytes,s)<0){err=errno;goto done;}
    stage=3;
    if(atom(kms,s,fb,0,&fence)<0){err=errno;goto done;}
    stage=4;
    err=completed(fence);
    if(!err){
        stage=5;
        usleep(900000);
    }
    if(atom(kms,s,0,0,NULL)<0)restore=errno;
    else if(!err)stage=6;
done:
    if(fence>=0)close(fence);
    dprintf(logfd,"<5>FL29SHOW %u %d %d\n",stage,err,restore);
}

static void run_test(int logfd) {
    int kms=-1,heap=-1;
    unsigned int step=1, format=0;
    if(prctl(PR_SET_NAME,"flame-kms",0,0,0)<0)goto out;
    struct pipe s={
        .pitch=ALIGN(WIDTH,64)*4,
        .conn={{.name="CRTC_ID"}},
        .c={{.name="ACTIVE"},{.name="MODE_ID"},{.name="OUT_FENCE_PTR"}},
        .p={{.name="CRTC_ID"},{.name="FB_ID"},{.name="CRTC_X"},{.name="CRTC_Y"},
            {.name="CRTC_W"},{.name="CRTC_H"},{.name="SRC_X"},{.name="SRC_Y"},
            {.name="SRC_W"},{.name="SRC_H"},{.name="IN_FENCE_FD"}},
    };

    for(int i=0;i<4;i++){
        char path[32];
        snprintf(path,sizeof(path),"/dev/dri/card%d",i);
        kms=dev(path,false);
        if(kms<0)continue;
        if(!checked_name(kms,"simpledrm"))break;
        close(kms);kms=-1;
    }
    if(kms<0){errno=ENODEV;goto out;}
    step=2;
    if(need_cap(kms,DRM_CAP_PRIME,DRM_PRIME_CAP_IMPORT)<0)goto out;
    struct drm_set_client_cap cap={.capability=DRM_CLIENT_CAP_UNIVERSAL_PLANES,.value=1};
    step=3;
    if (xioctl(kms,DRM_IOCTL_SET_CLIENT_CAP,&cap)<0) goto out;
    cap.capability=DRM_CLIENT_CAP_ATOMIC;
    if (xioctl(kms,DRM_IOCTL_SET_CLIENT_CAP,&cap)<0) goto out;
    step=4;
    if (select_pipe(kms,&s)<0) goto out;

    format=s.format==DRM_FORMAT_ABGR8888?1:2;
    step=5;
    heap=open("/dev/dma_heap/system",O_RDWR|O_CLOEXEC|O_NOFOLLOW);
    if(heap<0)goto out;
    struct dma_heap_allocation_data a={.len=(uint64_t)s.pitch*HEIGHT,.fd_flags=O_RDWR|O_CLOEXEC};
    if(xioctl(heap,DMA_HEAP_IOCTL_ALLOC,&a)<0)goto out;
    step=6;
    struct drm_prime_handle prime={.fd=(int)a.fd};
    if(xioctl(kms,DRM_IOCTL_PRIME_FD_TO_HANDLE,&prime)<0)goto out;
    step=7;
    struct drm_mode_fb_cmd2 fb={.width=WIDTH,.height=HEIGHT,.pixel_format=s.format,
        .handles={prime.handle},.pitches={s.pitch}};
    if(xioctl(kms,DRM_IOCTL_MODE_ADDFB2,&fb)<0)goto out;
    step=8;
    if(atom(kms,&s,fb.fb_id,DRM_MODE_ATOMIC_TEST_ONLY,NULL)<0)goto out;
    step=9;
    present(logfd,kms,&s,fb.fb_id,(int)a.fd,(size_t)a.len);
out:
    report(logfd,step,step==9?0:errno,format);
    // The short-lived child owns every DRM handle and fd.
    _exit(0);
}

void flame_preflight(void);
void flame_preflight(void) {
    int logfd=open("/dev/kmsg",O_WRONLY|O_CLOEXEC);
    pid_t pid=fork();
    if(!pid)run_test(logfd);
    if(pid<0)report(logfd,0,errno,0);
    else {
        int status=0;
        for(int i=0;i<100;i++){
            pid_t done=waitpid(pid,&status,WNOHANG);
            if(done==pid){
                if(!WIFEXITED(status)||WEXITSTATUS(status))report(logfd,0,EIO,0);
                goto finish;
            }
            if(done<0&&errno!=EINTR)goto finish;
            usleep(50000);
        }
        kill(pid,SIGKILL);
        waitpid(pid,&status,WNOHANG);
        report(logfd,0,ETIMEDOUT,0);
    }
finish:
    if(logfd>=0)close(logfd);
}
