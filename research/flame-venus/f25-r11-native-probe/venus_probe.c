/* SPDX-License-Identifier: BSD-3-Clause
 * Explicit, one-shot Qualcomm Venus H.264 V4L2 decoder proof.
 * No codec library, no module load/bind, no framework or security changes. */
#define _GNU_SOURCE
#include <sys/types.h>
#include <sys/stat.h>
#include <sys/file.h>
#include <sys/mman.h>
#include <sys/ioctl.h>
#include <sys/time.h>
#include <linux/videodev2.h>
#include <fcntl.h>
#include <poll.h>
#include <unistd.h>
#include <errno.h>
#include <inttypes.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <ctype.h>
#include <signal.h>
#include <time.h>
#include <limits.h>
#include <stdarg.h>
#include "fixture_expected.h"

#define MAX_BUFS 32
#define MAX_MAP (16u*1024u*1024u)
#define OUT V4L2_BUF_TYPE_VIDEO_OUTPUT_MPLANE
#define CAP V4L2_BUF_TYPE_VIDEO_CAPTURE_MPLANE
#define MARKER "/data/local/tmp/flame-venus-v4l2.once"
static volatile sig_atomic_t cancelled;
static uint8_t stream[FIX_SIZE];
static int64_t start_ms,deadline;
static const char *fail="not_started";
struct buf {void *p;size_t len;bool queued;};
struct queue {enum v4l2_buf_type type;unsigned count;bool allocated,streaming;struct buf b[MAX_BUFS];};
struct dec {int fd,once;struct queue out,cap;unsigned submitted,consumed,frames,matched,ts_ok,source_changes;bool stop,last,eos;uint32_t stride,w,h;struct v4l2_rect visible;};

static int64_t now_ms(void){struct timespec t;if(clock_gettime(CLOCK_MONOTONIC,&t))return -1;return (int64_t)t.tv_sec*1000+t.tv_nsec/1000000;}
static void note(const char *fmt,...){va_list a;printf("T+%" PRId64 "ms ",now_ms()-start_ms);va_start(a,fmt);vprintf(fmt,a);va_end(a);putchar('\n');fflush(stdout);}
static bool bad(const char *why){fail=why;note("FAIL stage=%s errno=%d",why,errno);return false;}
static void term(int n){(void)n;cancelled=1;}
static void hard_timeout(int n){(void)n;const char t[]="RESULT status=HARD_TIMEOUT code=124; kernel release not verified\n";(void)write(STDERR_FILENO,t,sizeof(t)-1);_exit(124);}
static bool running(void){return !cancelled&&now_ms()>=0&&now_ms()<deadline;}
static int xio(int fd,unsigned long cmd,void *arg,const char*name,bool dq){
    if(!dq)note("ioctl begin %s",name);
    int r;do{r=ioctl(fd,cmd,arg);}while(r<0&&errno==EINTR&&!cancelled);
    int e=errno;
    /* ACK V4L2 event queue: an empty nonblocking VIDIOC_DQEVENT is ENOENT;
     * DQBUF uses EAGAIN. Never generalize ENOENT to any other ioctl. */
    bool empty_event=(cmd==VIDIOC_DQEVENT&&(e==ENOENT||e==EAGAIN));
    if(!dq||r>=0||(!empty_event&&e!=EAGAIN&&e!=EPIPE))note("ioctl end %s rc=%d errno=%d",name,r,r<0?e:0);
    errno=e;return r;
}
#define IO(fd,cmd,arg) xio(fd,cmd,arg,#cmd,false)
#define DQ(fd,cmd,arg) xio(fd,cmd,arg,#cmd,true)

static uint64_t fnv(const uint8_t*p,size_t n){uint64_t h=UINT64_C(14695981039346656037);while(n--)h=(h^*p++)*UINT64_C(1099511628211);return h;}
static bool fixture_ok(const uint8_t*b,size_t n){
    if(n!=FIX_SIZE||fnv(b,n)!=FIX_FNV)return false;
    size_t end=0;
    for(unsigned i=0;i<FIX_N;i++){
        size_t a=fixture_aus[i].offset,z=fixture_aus[i].size;
        if(a!=end||z<5||z>n-a)return false;
        if(b[a]||b[a+1]||b[a+2]||b[a+3]!=1||(b[a+4]&31)!=9)return false;
        end=a+z;
    }
    return end==n;
}
static bool read_fixture(const char *path){
    int fd=open(path,O_RDONLY|O_CLOEXEC|O_NOFOLLOW);
    if(fd<0)return bad("fixture_open");
    struct stat s;if(fstat(fd,&s)||!S_ISREG(s.st_mode)||s.st_size!=FIX_SIZE){close(fd);return bad("fixture_stat");}
    size_t n=0;while(n<sizeof stream){ssize_t z=read(fd,stream+n,sizeof stream-n);if(z<0&&errno==EINTR&&!cancelled)continue;if(z<=0){close(fd);return bad("fixture_read");}n+=(size_t)z;}
    close(fd);if(!fixture_ok(stream,n))return bad("fixture_hash_or_AU");
    note("fixture original 24 frames H264 AnnexB bytes=%zu fnv=%016" PRIx64,n,fnv(stream,n));return true;
}
static bool means(const uint8_t *p,size_t n,unsigned stride,unsigned x0,unsigned y0,unsigned w,unsigned h,unsigned out[4]){
    if(!p||w!=FIX_W||h!=FIX_H||stride<w||x0>stride-w||y0>UINT_MAX-h)return false;
    uint64_t need=(uint64_t)(y0+h-1)*stride+x0+w;
    if(need>n)return false;
    for(unsigned j=0;j<2;j++)for(unsigned i=0;i<2;i++){
        unsigned cx=x0+(i?3:1)*w/4,cy=y0+(j?3:1)*h/4,sum=0;
        for(unsigned y=cy-4;y<cy+4;y++)for(unsigned x=cx-4;x<cx+4;x++)sum+=p[(size_t)y*stride+x];
        out[j*2+i]=(sum+32)/64;
    }
    return true;
}
static bool match(unsigned i,const unsigned y[4]){
    if(i>=FIX_N)return false;
    for(unsigned j=0;j<4;j++)if(abs((int)y[j]-fixture_aus[i].y[j])>6)return false;
    return true;
}
static int selftest(void){
    const unsigned stride=384,x0=16,y0=16;size_t n=(size_t)(FIX_H+y0)*stride;uint8_t *p=malloc(n);
    if(!p)return 1;
    for(unsigned i=0;i<FIX_N;i++){
        memset(p,0xa5,n);
        for(unsigned y=0;y<FIX_H;y++)for(unsigned x=0;x<FIX_W;x++)p[(size_t)(y+y0)*stride+x+x0]=fixture_aus[i].y[(y>=FIX_H/2)*2+(x>=FIX_W/2)];
        unsigned m[4];if(!means(p,n,stride,x0,y0,FIX_W,FIX_H,m)||!match(i,m)||match((i+1)%FIX_N,m)||means(p,1,stride,x0,y0,FIX_W,FIX_H,m)){free(p);return 1;}
    }
    memset(p,0,n);unsigned m[4];bool reject=means(p,n,stride,x0,y0,FIX_W,FIX_H,m)&&!match(0,m);
    free(p);if(!reject)return 1;puts("OFFLINE SELFTEST: stride/crop, all 24 expected frames, wrong order/zero/truncated rejection PASS. Not hardware.");return 0;
}
static bool read_text(const char *p,char*b,size_t len){
    int fd=open(p,O_RDONLY|O_CLOEXEC|O_NOFOLLOW);if(fd<0)return false;
    ssize_t r=read(fd,b,len-1);int e=errno;close(fd);errno=e;
    if(r<=0||r==(ssize_t)len-1)return false;
    b[r]=0;while(r&&isspace((unsigned char)b[r-1]))b[--r]=0;return r>0;
}
static bool uuid_ok(const char*p){if(strlen(p)!=36)return false;for(unsigned i=0;i<36;i++)if(i==8||i==13||i==18||i==23){if(p[i]!='-')return false;}else if(!isxdigit((unsigned char)p[i]))return false;return true;}
static bool valid_dev(const char *p){
    if(strncmp(p,"/dev/video",10))return false;
    const char *s=p+10;if(!*s||strlen(s)>3)return false;
    for(;*s;s++)if(!isdigit((unsigned char)*s))return false;
    return true;
}
static bool cap_sys_admin(void){
    char st[8192];if(getuid()!=0||geteuid()!=0||!read_text("/proc/self/status",st,sizeof st))return false;
    const char*p=strstr(st,"\nCapEff:");if(!p)return false;
    char*end=NULL;errno=0;unsigned long long caps=strtoull(p+8,&end,16);
    return end&&end>p+8&&!errno&&(caps&(UINT64_C(1)<<21));
}
static bool hfi_ready_text(const char *status,const char *profile){
    char wanted[64];snprintf(wanted,sizeof wanted,"HFI_READY_UNVERIFIED_FRAME profile=%s",profile);
    return !strcmp(status,wanted);
}
static bool preflight(const char *dev,const char*boot,const char*profile){
    char a[PATH_MAX],b[PATH_MAX],name[64],id[64];struct stat st;
    if(!valid_dev(dev)||!uuid_ok(boot)||(strcmp(profile,"192")&&strcmp(profile,"456")))return bad("args");
    if(!read_text("/proc/sys/kernel/random/boot_id",id,sizeof id)||strcmp(id,boot))return bad("boot_id_changed");
    if(!read_text("/sys/fs/selinux/enforce",name,sizeof name)||strcmp(name,"1"))return bad("selinux_not_confirmed_enforcing");
    if(!cap_sys_admin())return bad("reviewed_driver_requires_admin");
    if(!read_text("/sys/bus/platform/devices/aa00000.video-codec/flame_status",name,sizeof name)||!hfi_ready_text(name,profile))return bad("hfi_not_ready_or_wrong_profile");
    if(!read_text("/sys/module/venus_core/parameters/flame_sm8150_decode",name,sizeof name)||strcmp(name,"Y")||
       !read_text("/sys/module/venus_core/parameters/flame_sm8150_qtbl",name,sizeof name)||strcmp(name,profile)||
       !read_text("/sys/module/flame_venus_gate/parameters/enumerate",name,sizeof name)||strcmp(name,"Y"))return bad("reviewed_module_parameter_mismatch");
    if(!lstat("/sys/module/venus_enc",&st)||errno!=ENOENT)return bad("encoder_module_present_or_unknown");
    note("reviewed physical HFI ready profile=%s; no encoder; CAP_SYS_ADMIN",profile);
    if(lstat(dev,&st)||!S_ISCHR(st.st_mode))return bad("not_named_character_node");
    snprintf(a,sizeof a,"/sys/class/video4linux/%s/name",dev+5);
    if(!read_text(a,name,sizeof name)||strcmp(name,"qcom-venus-decoder"))return bad("not_qcom_venus_decoder_sysfs");
    snprintf(a,sizeof a,"/sys/class/video4linux/%s/device",dev+5);
    if(!realpath(a,b)||!strstr(b,"/aa00000.video-codec"))return bad("not_flame_venus_physical_parent");
    note("physical gate node=%s parent=%s boot_id=%s",dev,b,boot);return true;
}
static bool once_lock(struct dec *d,const char *boot){
    bool fresh=true;int fd=open(MARKER,O_CREAT|O_EXCL|O_RDWR|O_NOFOLLOW|O_CLOEXEC,0600);
    if(fd<0&&errno==EEXIST){fresh=false;fd=open(MARKER,O_RDWR|O_NOFOLLOW|O_CLOEXEC);}
    if(fd<0)return bad("once_marker_open");
    d->once=fd;struct stat s;if(fstat(fd,&s)||!S_ISREG(s.st_mode)||s.st_nlink!=1||s.st_uid!=geteuid()||(s.st_mode&07777)!=0600||s.st_size>37)return bad("once_marker_identity");
    if(flock(fd,LOCK_EX|LOCK_NB))return bad("another_probe_in_progress");
    if(!fresh){
        char prior[64]={0};ssize_t n=pread(fd,prior,sizeof prior-1,0);
        if(n!=36||!uuid_ok(prior)||!strcmp(prior,boot))return bad("already_attempted_or_marker_invalid");
    }
    if(ftruncate(fd,0)||pwrite(fd,boot,36,0)!=36||fsync(fd))return bad("once_marker_commit");
    note("one-shot marker committed before any video open");return true;
}
static bool query_cap(struct dec*d,const char *dev){
    struct stat a,b;if(lstat(dev,&a)||!S_ISCHR(a.st_mode))return bad("node_lstat");
    note("open begin actual hardware %s",dev);
    d->fd=open(dev,O_RDWR|O_NONBLOCK|O_CLOEXEC|O_NOFOLLOW);
    if(d->fd<0)return bad("video_open");
    if(fstat(d->fd,&b)||a.st_ino!=b.st_ino||a.st_dev!=b.st_dev||a.st_rdev!=b.st_rdev||!S_ISCHR(b.st_mode))return bad("video_fd_identity");
    struct v4l2_capability c={0};if(IO(d->fd,VIDIOC_QUERYCAP,&c))return bad("querycap");
    uint32_t caps=(c.capabilities&V4L2_CAP_DEVICE_CAPS)?c.device_caps:c.capabilities;
    note("QUERYCAP driver=%.16s card=%.32s bus=%.32s caps=%08x",c.driver,c.card,c.bus_info,caps);
    if(strncmp((char*)c.driver,"qcom-venus",sizeof c.driver)||strncmp((char*)c.card,"Qualcomm Venus video decoder",sizeof c.card)||strncmp((char*)c.bus_info,"platform:qcom-venus",sizeof c.bus_info)||
        (caps&(V4L2_CAP_VIDEO_M2M_MPLANE|V4L2_CAP_STREAMING))!=(V4L2_CAP_VIDEO_M2M_MPLANE|V4L2_CAP_STREAMING))return bad("querycap_not_venus_m2m");
    return true;
}
static void fourcc(uint32_t v,char s[5]){for(unsigned i=0;i<4;i++)s[i]=(char)(v>>(8*i));s[4]=0;}
static bool enum_fmt(int fd,enum v4l2_buf_type type,uint32_t wanted){
    bool yes=false;for(unsigned i=0;i<64;i++){struct v4l2_fmtdesc f={.index=i,.type=type};if(DQ(fd,VIDIOC_ENUM_FMT,&f)){if(errno==EINVAL)break;return bad("enum_fmt");}char p[5];fourcc(f.pixelformat,p);note("ENUM_FMT type=%u fourcc=%s flags=%08x",type,p,f.flags);if(f.pixelformat==wanted)yes=true;}
    if(!yes)return bad("required_fourcc_missing");
    return true;
}
static bool setfmt(int fd,enum v4l2_buf_type type,uint32_t pix){
    struct v4l2_format f={.type=type};struct v4l2_pix_format_mplane*p=&f.fmt.pix_mp;p->width=FIX_W;p->height=FIX_H;p->pixelformat=pix;p->field=V4L2_FIELD_NONE;p->num_planes=1;
    if(type==OUT)p->plane_fmt[0].sizeimage=256*1024;
    if(IO(fd,VIDIOC_S_FMT,&f))return bad("s_fmt");
    char s[5];fourcc(p->pixelformat,s);note("S_FMT type=%u %s %ux%u planes=%u size=%u stride=%u",type,s,p->width,p->height,p->num_planes,p->plane_fmt[0].sizeimage,p->plane_fmt[0].bytesperline);
    if(p->pixelformat!=pix||p->num_planes!=1||p->width!=FIX_W||p->height!=FIX_H)return bad("s_fmt_changed_fixture");
    return true;
}
static void initbuf(struct v4l2_buffer*b,struct v4l2_plane*p,struct queue*q,unsigned i){
    memset(b,0,sizeof *b);memset(p,0,sizeof(*p)*VIDEO_MAX_PLANES);b->type=q->type;b->memory=V4L2_MEMORY_MMAP;b->index=i;b->length=VIDEO_MAX_PLANES;b->m.planes=p;
}
static bool reqbuf(struct dec*d,struct queue*q,unsigned want){
    struct v4l2_requestbuffers r={.count=want,.type=q->type,.memory=V4L2_MEMORY_MMAP};
    if(IO(d->fd,VIDIOC_REQBUFS,&r))return bad("reqbufs");
    q->allocated=true;
    note("REQBUFS type=%u requested=%u actual=%u",q->type,want,r.count);
    if(!r.count||r.count>MAX_BUFS)return bad("reqbuf_count");
    q->count=r.count;
    for(unsigned i=0;i<q->count;i++){
        struct v4l2_buffer b;struct v4l2_plane p[VIDEO_MAX_PLANES];initbuf(&b,p,q,i);
        if(IO(d->fd,VIDIOC_QUERYBUF,&b)||b.length!=1||!p[0].length||p[0].length>MAX_MAP)return bad("querybuf_layout");
        void*a=mmap(NULL,p[0].length,PROT_READ|PROT_WRITE,MAP_SHARED,d->fd,p[0].m.mem_offset);
        if(a==MAP_FAILED)return bad("mmap");
        q->b[i]=(struct buf){.p=a,.len=p[0].length};
    }
    return true;
}
static bool qbuf(struct dec*d,struct queue*q,unsigned i){
    if(i>=q->count||q->b[i].queued||!q->b[i].p)return bad("qbuf_state");
    struct v4l2_buffer b;struct v4l2_plane p[VIDEO_MAX_PLANES];initbuf(&b,p,q,i);b.length=1;p[0].length=q->b[i].len;
    if(q->type==OUT){
        unsigned k=d->submitted;if(k>=FIX_N||fixture_aus[k].size>q->b[i].len)return bad("output_au_size");
        memcpy(q->b[i].p,stream+fixture_aus[k].offset,fixture_aus[k].size);p[0].bytesused=fixture_aus[k].size;
        b.timestamp.tv_sec=1+k/FIX_FPS;b.timestamp.tv_usec=(k%FIX_FPS)*(1000000/FIX_FPS);
        note("QBUF coded AU=%u index=%u bytes=%u ts=%lld.%06ld",k,i,p[0].bytesused,(long long)b.timestamp.tv_sec,(long)b.timestamp.tv_usec);
    }
    if(IO(d->fd,VIDIOC_QBUF,&b))return bad("queue_buffer");
    q->b[i].queued=true;if(q->type==OUT)d->submitted++;return true;
}
static bool streamon(struct dec*d,struct queue*q){enum v4l2_buf_type t=q->type;if(IO(d->fd,VIDIOC_STREAMON,&t))return bad("streamon");q->streaming=true;note("STREAMON type=%u",t);return true;}
static bool cap_setup(struct dec*d){
    struct v4l2_format f={.type=CAP};if(IO(d->fd,VIDIOC_G_FMT,&f))return bad("capture_g_fmt");
    struct v4l2_pix_format_mplane*p=&f.fmt.pix_mp;d->w=p->width;d->h=p->height;d->stride=p->plane_fmt[0].bytesperline;
    char four[5];fourcc(p->pixelformat,four);note("SOURCE_CHANGE CAPTURE %s %ux%u stride=%u planes=%u size=%u",four,d->w,d->h,d->stride,p->num_planes,p->plane_fmt[0].sizeimage);
    if(p->pixelformat!=V4L2_PIX_FMT_NV12||p->num_planes!=1||d->stride<d->w||d->w<FIX_W||d->h<FIX_H||d->w>FIX_W+128||d->h>FIX_H+32)return bad("capture_format_geometry");
    struct v4l2_selection s={.type=V4L2_BUF_TYPE_VIDEO_CAPTURE,.target=V4L2_SEL_TGT_COMPOSE};
    if(IO(d->fd,VIDIOC_G_SELECTION,&s))return bad("capture_compose");
    d->visible=s.r;note("COMPOSE left=%d top=%d %ux%u",s.r.left,s.r.top,s.r.width,s.r.height);
    if(s.r.left<0||s.r.top<0||s.r.width!=FIX_W||s.r.height!=FIX_H||(uint64_t)s.r.left+s.r.width>d->w||(uint64_t)s.r.top+s.r.height>d->h)return bad("capture_visible_geometry");
    struct v4l2_control ctrl={.id=V4L2_CID_MIN_BUFFERS_FOR_CAPTURE};if(IO(d->fd,VIDIOC_G_CTRL,&ctrl))return bad("capture_min_buffers");
    if(ctrl.value<1||ctrl.value>MAX_BUFS)return bad("capture_min_range");
    unsigned want=(unsigned)ctrl.value+4;
    if(want>MAX_BUFS)want=MAX_BUFS;
    if(!reqbuf(d,&d->cap,want)||d->cap.count<(unsigned)ctrl.value)return bad("capture_alloc");
    for(unsigned i=0;i<d->cap.count;i++)if(!qbuf(d,&d->cap,i))return false;
    return streamon(d,&d->cap);
}
static bool events(struct dec*d,bool*progress){
    for(unsigned i=0;i<16;i++){
        struct v4l2_event e={0};if(DQ(d->fd,VIDIOC_DQEVENT,&e)){
            /* Linux 6.18 v4l2_event.c returns ENOENT for the empty event list;
             * also accept EAGAIN for nonblocking event implementations.
             * Neither is progress: the poll/8s/30s/45s bounds remain active. */
            if(errno==ENOENT||errno==EAGAIN)return true;
            return bad("dqevent");
        }
        *progress=true;note("EVENT type=%u changes=%u pending=%u",e.type,e.type==V4L2_EVENT_SOURCE_CHANGE?e.u.src_change.changes:0,e.pending);
        if(e.type==V4L2_EVENT_SOURCE_CHANGE){
            if(!(e.u.src_change.changes&V4L2_EVENT_SRC_CH_RESOLUTION)||d->source_changes++)return bad("unexpected_source_change");
            if(!cap_setup(d))return false;
        }else if(e.type==V4L2_EVENT_EOS){if(!d->stop)return bad("premature_eos");d->eos=true;}
    }
    return bad("event_flood");
}
static bool capture_frame(struct dec*d,struct v4l2_buffer*b,struct v4l2_plane*p){
    if(p[0].data_offset>p[0].bytesused||p[0].bytesused>d->cap.b[b->index].len)return bad("capture_payload_bounds");
    /* V4L2 plane bytesused includes data_offset. An empty LAST may have a
     * nonzero valid offset; it is not an extra picture. */
    if(p[0].bytesused==p[0].data_offset)return true;
    if(d->frames>=FIX_N)return bad("capture_payload_bounds");
    unsigned y[4];if(!means((uint8_t*)d->cap.b[b->index].p+p[0].data_offset,p[0].bytesused-p[0].data_offset,d->stride,d->visible.left,d->visible.top,d->visible.width,d->visible.height,y))return bad("capture_luma_bounds");
    unsigned i=d->frames++;bool good=match(i,y);
    bool ts=(b->timestamp.tv_sec==(long)(1+i/FIX_FPS)&&b->timestamp.tv_usec==(long)((i%FIX_FPS)*(1000000/FIX_FPS)));
    d->matched+=good;d->ts_ok+=ts;
    note("FRAME n=%u bytes=%u offset=%u seq=%u flags=%08x ts=%lld.%06ld y=%u,%u,%u,%u expected=%u,%u,%u,%u content=%s timestamp=%s",i,p[0].bytesused,p[0].data_offset,b->sequence,b->flags,(long long)b->timestamp.tv_sec,(long)b->timestamp.tv_usec,y[0],y[1],y[2],y[3],fixture_aus[i].y[0],fixture_aus[i].y[1],fixture_aus[i].y[2],fixture_aus[i].y[3],good?"match":"BAD",ts?"match":"BAD");
    if(!good)return bad("decoded_content_mismatch");
    return true;
}
static bool dequeue(struct dec*d,struct queue*q,bool*progress){
    if(!q->streaming)return true;
    for(unsigned n=0;n<MAX_BUFS;n++){
        struct v4l2_buffer b;struct v4l2_plane p[VIDEO_MAX_PLANES];initbuf(&b,p,q,0);
        if(DQ(d->fd,VIDIOC_DQBUF,&b)){
            if(errno==EAGAIN||(errno==EPIPE&&q->type==CAP&&d->last))return true;
            return bad("dequeue_buffer");
        }
        *progress=true;
        if(b.length!=1||b.index>=q->count||!q->b[b.index].queued)return bad("dequeue_buffer_identity");
        q->b[b.index].queued=false;
        note("DQBUF type=%u index=%u bytes=%u flags=%08x seq=%u",q->type,b.index,p[0].bytesused,b.flags,b.sequence);
        if(b.flags&V4L2_BUF_FLAG_ERROR)return bad("v4l2_buffer_error");
        if(q->type==OUT){d->consumed++;if(d->consumed>d->submitted)return bad("input_count");}
        else{
            if(d->last)return bad("capture_after_last");
            if(p[0].bytesused==p[0].data_offset&&!(b.flags&V4L2_BUF_FLAG_LAST))return bad("empty_capture_not_last");
            if(!capture_frame(d,&b,p))return false;
            if(b.flags&V4L2_BUF_FLAG_LAST){if(!d->stop)return bad("last_before_stop");d->last=true;return true;}
            if(!qbuf(d,q,b.index))return false;
        }
    }
    return true;
}
static bool decode(struct dec*d){
    if(!enum_fmt(d->fd,OUT,V4L2_PIX_FMT_H264)||!enum_fmt(d->fd,CAP,V4L2_PIX_FMT_NV12))return false;
    struct v4l2_decoder_cmd cmd={.cmd=V4L2_DEC_CMD_STOP};if(IO(d->fd,VIDIOC_TRY_DECODER_CMD,&cmd))return bad("try_stop");
    struct v4l2_event_subscription s={.type=V4L2_EVENT_SOURCE_CHANGE};if(IO(d->fd,VIDIOC_SUBSCRIBE_EVENT,&s))return bad("subscribe_src_change");
    s=(struct v4l2_event_subscription){.type=V4L2_EVENT_EOS};if(IO(d->fd,VIDIOC_SUBSCRIBE_EVENT,&s))return bad("subscribe_eos");
    if(!setfmt(d->fd,OUT,V4L2_PIX_FMT_H264)||!setfmt(d->fd,CAP,V4L2_PIX_FMT_NV12)||!reqbuf(d,&d->out,4))return false;
    for(unsigned i=0;i<d->out.count&&d->submitted<4;i++)if(!qbuf(d,&d->out,i))return false;
    if(!streamon(d,&d->out))return false;
    int64_t last_progress=now_ms();
    while(running()){
        bool progress=false;
        if(!events(d,&progress)||!dequeue(d,&d->out,&progress)||!dequeue(d,&d->cap,&progress))return false;
        if(!d->last){
            /* Stateful decoder initialization may consume multiple coded
             * buffers before SOURCE_CHANGE. Recycle real completed OUTPUT
             * slots even before CAPTURE is configured; never exceed the
             * allocated queue or the 24 fixture AUs. */
            for(unsigned i=0;i<d->out.count&&d->submitted<FIX_N;i++)if(!d->out.b[i].queued){if(!qbuf(d,&d->out,i))return false;progress=true;}
            if(d->cap.streaming&&d->submitted==FIX_N&&!d->stop){cmd=(struct v4l2_decoder_cmd){.cmd=V4L2_DEC_CMD_STOP};if(IO(d->fd,VIDIOC_DECODER_CMD,&cmd))return bad("decoder_drain");d->stop=true;progress=true;note("DRAIN submitted=%u consumed=%u",d->submitted,d->consumed);}
        }
        if(d->last&&d->eos&&d->consumed==FIX_N){
            if(d->frames!=FIX_N||d->matched!=FIX_N||d->source_changes!=1)return bad("not_all_real_frames");
            return true;
        }
        if(progress){last_progress=now_ms();continue;}
        if(now_ms()-last_progress>=8000)return bad("no_progress_8s");
        struct pollfd p={.fd=d->fd,.events=POLLPRI|POLLIN|POLLOUT};
        int r=poll(&p,1,100);if(r<0&&errno!=EINTR)return bad("poll");
        if(r>0&&(p.revents&(POLLNVAL|POLLHUP)))return bad("poll_device_lost");
        /* Before CAPTURE setup, V4L2 m2m may report POLLERR. Avoid a hot spin;
         * actual command/DQ error and no progress still fail closed. */
        if(r>0){struct timespec t={.tv_nsec=10000000};nanosleep(&t,NULL);}
    }
    return bad(cancelled?"cancelled":"logical_deadline");
}
static bool stop_queue(struct dec*d,struct queue*q){
    if(!q->streaming)return true;
    enum v4l2_buf_type t=q->type;
    if(IO(d->fd,VIDIOC_STREAMOFF,&t))return false;
    q->streaming=false;return true;
}
static bool unmap_queue(struct queue*q){
    bool ok=true;
    for(unsigned i=0;i<q->count;i++)if(q->b[i].p){
        if(munmap(q->b[i].p,q->b[i].len))ok=false;
        else q->b[i].p=NULL;
    }
    return ok;
}
static bool free_queue(struct dec*d,struct queue*q){
    if(!q->allocated)return true;
    struct v4l2_requestbuffers r={.count=0,.type=q->type,.memory=V4L2_MEMORY_MMAP};
    if(IO(d->fd,VIDIOC_REQBUFS,&r))return false;
    q->allocated=false;return true;
}
static bool cleanup(struct dec*d){
    bool ok=true;
    if(d->fd>=0){
        note("CLEANUP begin");
        /* Stop both queues before issuing either REQBUFS(0). On a real stop
         * failure do not submit more explicit firmware operations; unmap the
         * process' own VMAs and close. Driver teardown/quarantine is authoritative. */
        bool stopped=stop_queue(d,&d->cap)&&stop_queue(d,&d->out);
        bool unmap_cap=unmap_queue(&d->cap),unmap_out=unmap_queue(&d->out);
        ok=stopped&&unmap_cap&&unmap_out;
        if(ok)ok=free_queue(d,&d->cap)&&free_queue(d,&d->out);
        if(close(d->fd))ok=false;
        d->fd=-1;note("CLEANUP end rc=%d",ok?0:1);
    }
    if(d->once>=0)close(d->once);
    return ok;
}
/* A zero close()/STREAMOFF return alone did not prove firmware release on
 * R10. Recheck physical core state after closing the session. The outer host
 * must ALSO check the real firmware END-ack log and all teardown errors. */
static bool post_release_ready(const char *boot,const char *profile){
    char id[64],status[64],enforce[16];
    if(!read_text("/proc/sys/kernel/random/boot_id",id,sizeof id)||strcmp(id,boot)){
        note("POST_RELEASE boot identity unverified");return false;
    }
    if(!read_text("/sys/fs/selinux/enforce",enforce,sizeof enforce)||strcmp(enforce,"1")){
        note("POST_RELEASE Enforcing unverified");return false;
    }
    if(!read_text("/sys/bus/platform/devices/aa00000.video-codec/flame_status",status,sizeof status)){
        note("POST_RELEASE core status unreadable");return false;
    }
    note("POST_RELEASE core status=%s",status);
    return hfi_ready_text(status,profile);
}
int main(int argc,char**argv){
    setvbuf(stdout,NULL,_IOLBF,0);start_ms=now_ms();deadline=start_ms+30000;
    if(argc==3&&!strcmp(argv[1],"--selftest"))return read_fixture(argv[2])?selftest():1;
    if(argc!=6||strcmp(argv[1],"--reviewed-once")){fprintf(stderr,"usage: %s --reviewed-once /dev/videoN fixture.h264 boot-id 192|456\n",argv[0]);return 2;}
    note("PROBE_PID=%ld", (long)getpid());
    struct sigaction sa={.sa_handler=hard_timeout},st={.sa_handler=term};sigemptyset(&sa.sa_mask);sigemptyset(&st.sa_mask);
    if(start_ms<0||sigaction(SIGALRM,&sa,NULL)||sigaction(SIGTERM,&st,NULL)||sigaction(SIGINT,&st,NULL))return 3;
    sigset_t unblock;sigemptyset(&unblock);sigaddset(&unblock,SIGALRM);sigaddset(&unblock,SIGTERM);sigaddset(&unblock,SIGINT);
    if(sigprocmask(SIG_UNBLOCK,&unblock,NULL))return 3;
    alarm(45);
    struct dec d={.fd=-1,.once=-1,.out.type=OUT,.cap.type=CAP};
    int rc=3;bool ok=preflight(argv[2],argv[4],argv[5])&&read_fixture(argv[3]);
    if(ok){rc=4;ok=running()?once_lock(&d,argv[4]):bad("deadline_before_once");}
    if(ok){rc=5;ok=running()?query_cap(&d,argv[2]):bad("deadline_before_video_open");}
    if(ok){rc=7;ok=decode(&d);}
    if(ok){rc=d.ts_ok==FIX_N?0:8;}
    bool had_video=d.fd>=0;
    bool cleaned=cleanup(&d);
    if(had_video&&!post_release_ready(argv[4],argv[5]))cleaned=false;
    if(!cleaned){rc=9;}
    alarm(0);
    const char*status=rc==0?"PASS_HW_DECODE":(rc==8?"HW_CONTENT_OK_TIMESTAMP_BAD":(rc==9?"CLEANUP_FAILED":"FAIL"));
    note("RESULT status=%s code=%d stage=%s submitted=%u consumed=%u frames=%u matched=%u ts_matches=%u source=%u stop=%u last=%u eos=%u cleaned=%u",status,rc,ok?"complete":fail,d.submitted,d.consumed,d.frames,d.matched,d.ts_ok,d.source_changes,d.stop,d.last,d.eos,cleaned);
    return rc;
}
