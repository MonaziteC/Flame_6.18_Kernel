/* Offline test of actual userspace queue state machine with simulated ioctls.
 * Intentionally NOT evidence of hardware decoding. */
#define _GNU_SOURCE
#include <sys/types.h>
#include <sys/stat.h>
#include <sys/mman.h>
#include <sys/ioctl.h>
#include <linux/videodev2.h>
#include <unistd.h>
#include <poll.h>
#include <time.h>
#include <stdarg.h>
#include <assert.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <stdio.h>
#include <errno.h>
static int mock_ioctl(int,unsigned long,...);
static void *mock_mmap(void*,size_t,int,int,int,off_t);
static int mock_munmap(void*,size_t);
static int mock_close(int);
static int mock_poll(struct pollfd*,nfds_t,int);
static int mock_clock(clockid_t,struct timespec*);
static int mock_sleep(const struct timespec*,struct timespec*);
#define ioctl mock_ioctl
#define mmap mock_mmap
#define munmap mock_munmap
#define close mock_close
#define poll mock_poll
#define clock_gettime mock_clock
#define nanosleep mock_sleep
#define main unused_real_main
#include "venus_probe.c"
#undef main
#undef ioctl
#undef mmap
#undef munmap
#undef close
#undef poll
#undef clock_gettime
#undef nanosleep

enum mode {GOOD,CORRUPT,BUFFER_ERROR,NO_SOURCE,NO_LAST,NO_EOS,SHORT_PAYLOAD,EXTRA_CHANGE,CLEANUP_FAIL,
           ACK_DELAYED,EVENT_IO_ERROR,BUFFER_ENOENT,BUFFER_EPIPE,PTS_BAD,LAST_OFFSET,EMPTY_NONLAST_OFFSET,
           BAD_OFFSET,MIN32,EVENT_INTERRUPTED,POLL_LOST,RELEASE_REQBUF_FAIL,CLOSE_FAIL};
static enum mode mode;
static int64_t tick;
static unsigned submitted,consumed,frames,src_sent,eos_sent,events_called,polls,last_poll,empty_events,streamoff_calls,req0_calls;
static bool stop,last_sent,active[2],queued[2][MAX_BUFS],closed;
static unsigned au[2][MAX_BUFS],count[2],maps;
static void *ptr[2][MAX_BUFS];
static unsigned len[2][MAX_BUFS];
static unsigned qid(unsigned t){assert(t==OUT||t==CAP);return t==OUT?0:1;}
static int no(int e){errno=e;return -1;}
static int mock_ioctl(int fd,unsigned long cmd,...){
 assert(fd==77);va_list ap;va_start(ap,cmd);void*v=va_arg(ap,void*);va_end(ap);
 switch(cmd){
 case VIDIOC_ENUM_FMT:{struct v4l2_fmtdesc*f=v;if(f->index)return no(EINVAL);f->pixelformat=f->type==OUT?V4L2_PIX_FMT_H264:V4L2_PIX_FMT_NV12;return 0;}
 case VIDIOC_TRY_DECODER_CMD:return 0;
 case VIDIOC_SUBSCRIBE_EVENT:return 0;
 case VIDIOC_S_FMT:{struct v4l2_format*f=v;assert(f->fmt.pix_mp.width==FIX_W&&f->fmt.pix_mp.height==FIX_H);return 0;}
 case VIDIOC_REQBUFS:{struct v4l2_requestbuffers*r=v;unsigned q=qid(r->type);if(!r->count){assert(!active[0]&&!active[1]&&!maps);req0_calls++;
        if(mode==RELEASE_REQBUF_FAIL){return no(EIO);}count[q]=0;return 0;}count[q]=r->count;assert(count[q]<=MAX_BUFS);return 0;}
 case VIDIOC_QUERYBUF:{struct v4l2_buffer*b=v;unsigned q=qid(b->type);assert(b->index<count[q]);b->length=1;b->m.planes[0].length=q?384*FIX_H*3/2:256*1024;b->m.planes[0].m.mem_offset=(q+1)*0x10000000+b->index*0x100000;return 0;}
 case VIDIOC_QBUF:{struct v4l2_buffer*b=v;unsigned q=qid(b->type),i=b->index;assert(i<count[q]&&!queued[q][i]&&ptr[q][i]);queued[q][i]=true;
    if(!q){unsigned n=submitted++;assert(n<FIX_N&&b->m.planes[0].bytesused==fixture_aus[n].size&&!memcmp(ptr[q][i],stream+fixture_aus[n].offset,fixture_aus[n].size));au[q][i]=n;}
    return 0;}
 case VIDIOC_STREAMON:{unsigned q=qid(*(enum v4l2_buf_type*)v);active[q]=true;return 0;}
 case VIDIOC_DQEVENT:{struct v4l2_event*e=v;events_called++;
    if(mode==EVENT_IO_ERROR)return no(EIO);
    if(mode==EVENT_INTERRUPTED&&events_called==1)return no(EINTR);
    /* Reproduce actual first STREAMON followed by ENOENT; delay SOURCE_CHANGE
     * until coded slots have been reused and the user loop really polled. */
    bool src_ready=mode!=ACK_DELAYED||(submitted>=8&&polls>=3);
    if(active[0]&&!src_sent&&mode!=NO_SOURCE&&mode!=POLL_LOST&&src_ready){src_sent++;e->type=V4L2_EVENT_SOURCE_CHANGE;e->u.src_change.changes=V4L2_EVENT_SRC_CH_RESOLUTION;return 0;}
    if(mode==EXTRA_CHANGE&&src_sent==1&&active[1]){src_sent++;e->type=V4L2_EVENT_SOURCE_CHANGE;e->u.src_change.changes=V4L2_EVENT_SRC_CH_RESOLUTION;return 0;}
    bool eos_ready=mode!=ACK_DELAYED||polls>=last_poll+2;
    if(last_sent&&!eos_sent&&mode!=NO_EOS&&eos_ready){eos_sent++;e->type=V4L2_EVENT_EOS;return 0;}
    empty_events++;
    return no(mode==ACK_DELAYED||mode==NO_SOURCE||mode==NO_EOS||mode==POLL_LOST?ENOENT:EAGAIN);}
 case VIDIOC_G_FMT:{struct v4l2_format*f=v;assert(f->type==CAP);struct v4l2_pix_format_mplane*p=&f->fmt.pix_mp;p->width=FIX_W;p->height=FIX_H;p->pixelformat=V4L2_PIX_FMT_NV12;p->num_planes=1;p->plane_fmt[0].bytesperline=384;p->plane_fmt[0].sizeimage=384*FIX_H*3/2;return 0;}
 case VIDIOC_G_SELECTION:{struct v4l2_selection*s=v;s->r=(struct v4l2_rect){.width=FIX_W,.height=FIX_H};return 0;}
 case VIDIOC_G_CTRL:{struct v4l2_control*c=v;c->value=mode==MIN32?32:8;return 0;}
 case VIDIOC_DQBUF:{struct v4l2_buffer*b=v;unsigned q=qid(b->type);assert(active[q]);
    if(mode==BUFFER_ENOENT)return no(ENOENT);
    if(mode==BUFFER_EPIPE)return no(EPIPE);
    if(q&&last_sent)return no(EPIPE);
    if(q&&frames>=consumed&&!(stop&&frames==FIX_N&&mode!=NO_LAST))return no(EAGAIN);
    unsigned i;for(i=0;i<count[q];i++)if(queued[q][i])break;if(i==count[q])return no(EAGAIN);
    queued[q][i]=false;b->index=i;b->length=1;b->m.planes[0].length=len[q][i];b->flags=0;
    if(!q){b->sequence=consumed++;b->m.planes[0].bytesused=fixture_aus[au[q][i]].size;return 0;}
    if(frames==FIX_N){assert(stop);b->flags=V4L2_BUF_FLAG_LAST;last_sent=true;last_poll=polls;
        b->m.planes[0].bytesused=mode==LAST_OFFSET?64:0;
        b->m.planes[0].data_offset=mode==LAST_OFFSET?64:0;return 0;}
    unsigned n=frames++;b->sequence=n;b->timestamp.tv_sec=1+n/FIX_FPS;b->timestamp.tv_usec=(n%FIX_FPS)*(1000000/FIX_FPS);
    b->m.planes[0].bytesused=384*FIX_H*3/2;uint8_t*p=ptr[q][i];
    for(unsigned y=0;y<FIX_H;y++)for(unsigned x=0;x<FIX_W;x++)p[y*384+x]=fixture_aus[n].y[(y>=FIX_H/2)*2+(x>=FIX_W/2)];
    if(n==3&&mode==CORRUPT)memset(p,0,len[q][i]);
    if(n==3&&mode==BUFFER_ERROR)b->flags=V4L2_BUF_FLAG_ERROR;
    if(n==3&&mode==SHORT_PAYLOAD)b->m.planes[0].bytesused=100;
    if(n==3&&mode==PTS_BAD)b->timestamp.tv_usec++;
    if(n==3&&mode==EMPTY_NONLAST_OFFSET)b->m.planes[0].data_offset=b->m.planes[0].bytesused=64;
    if(n==3&&mode==BAD_OFFSET)b->m.planes[0].data_offset=b->m.planes[0].bytesused+1;
    return 0;}
 case VIDIOC_DECODER_CMD:assert(submitted==FIX_N&&active[0]&&active[1]);stop=true;return 0;
 case VIDIOC_STREAMOFF:{unsigned q=qid(*(enum v4l2_buf_type*)v);assert(maps>0);streamoff_calls++;
    if(mode==CLEANUP_FAIL){return no(EIO);}active[q]=false;return 0;}
 default:fprintf(stderr,"unhandled ioctl=%lu\n",cmd);abort();
 }
}
static void*mock_mmap(void*a,size_t n,int p,int f,int fd,off_t off){(void)a;(void)p;(void)f;assert(fd==77);unsigned q=(unsigned)(off/0x10000000)-1,i=(unsigned)(off%0x10000000)/0x100000;assert(q<2&&i<count[q]&&!ptr[q][i]);ptr[q][i]=calloc(1,n);len[q][i]=(unsigned)n;maps++;return ptr[q][i];}
static int mock_munmap(void*p,size_t n){for(unsigned q=0;q<2;q++)for(unsigned i=0;i<MAX_BUFS;i++)if(ptr[q][i]==p){assert(len[q][i]==n);free(p);ptr[q][i]=NULL;maps--;return 0;}abort();}
static int mock_close(int fd){if(fd==77){closed=true;return mode==CLOSE_FAIL?no(EIO):0;}return close(fd);}
static int mock_poll(struct pollfd*p,nfds_t n,int ms){assert(n==1&&p->fd==77);polls++;
    if(mode==POLL_LOST){p->revents=POLLHUP;return 1;}
    if(mode==ACK_DELAYED&&!active[1]){p->revents=POLLERR;return 1;}
    tick+=ms;return 0;}
static int mock_clock(clockid_t c,struct timespec*t){(void)c;t->tv_sec=tick/1000;t->tv_nsec=(tick%1000)*1000000;return 0;}
static int mock_sleep(const struct timespec*t,struct timespec*r){(void)r;tick+=t->tv_sec*1000+t->tv_nsec/1000000;return 0;}
static void trial(enum mode m,bool expect,const char*why){
    mode=m;tick=start_ms=0;deadline=30000;cancelled=0;fail="none";
    submitted=consumed=frames=src_sent=eos_sent=maps=events_called=polls=last_poll=empty_events=streamoff_calls=req0_calls=0;stop=last_sent=closed=false;
    memset(active,0,sizeof active);memset(queued,0,sizeof queued);memset(count,0,sizeof count);memset(ptr,0,sizeof ptr);
    struct dec d={.fd=77,.once=-1,.out.type=OUT,.cap.type=CAP};bool ok=decode(&d);assert(ok==expect);
    if(!expect)assert(!strcmp(fail,why));
    if(ok)assert(d.submitted==24&&d.consumed==24&&d.frames==24&&d.matched==24&&d.ts_ok==(m==PTS_BAD?23:24)&&d.source_changes==1&&d.stop&&d.last&&d.eos);
    if(m==ACK_DELAYED)assert(polls>=5&&empty_events>=5&&src_sent==1&&eos_sent==1);
    if(m==NO_SOURCE)assert(d.submitted==24&&d.consumed==24&&!d.source_changes&&!d.stop&&polls>=1);
    if(m==MIN32)assert(d.cap.count==32);
    assert(cleanup(&d)==(m!=CLEANUP_FAIL&&m!=RELEASE_REQBUF_FAIL&&m!=CLOSE_FAIL));assert(!maps&&closed);
    if(m==CLEANUP_FAIL)assert(streamoff_calls==1&&req0_calls==0);
    if(m==RELEASE_REQBUF_FAIL)assert(streamoff_calls==2&&req0_calls==1);
    if(ok&&m!=CLEANUP_FAIL&&m!=RELEASE_REQBUF_FAIL)assert(streamoff_calls==2&&req0_calls==2);
    printf("MOCK_CASE %d PASS decode=%d stage=%s\n",m,ok,fail);
}
int main(int argc,char**argv){assert(argc==2);start_ms=0;assert(read_fixture(argv[1]));
    assert(hfi_ready_text("HFI_READY_UNVERIFIED_FRAME profile=456","456"));
    assert(!hfi_ready_text("HFI_READY_UNVERIFIED_FRAME profile=192","456"));
    assert(!hfi_ready_text("FAILED_STOPPED profile=456","456"));
    assert(!hfi_ready_text("FAILED_QUARANTINED profile=456","456"));
    assert(!hfi_ready_text("STARTING profile=456","456"));
    assert(!hfi_ready_text("HFI_READY_UNVERIFIED_FRAME profile=456 extra","456"));trial(GOOD,true,"");trial(CORRUPT,false,"decoded_content_mismatch");trial(BUFFER_ERROR,false,"v4l2_buffer_error");trial(NO_SOURCE,false,"no_progress_8s");trial(NO_LAST,false,"no_progress_8s");trial(NO_EOS,false,"no_progress_8s");trial(SHORT_PAYLOAD,false,"capture_luma_bounds");trial(EXTRA_CHANGE,false,"unexpected_source_change");trial(CLEANUP_FAIL,true,"");
    trial(ACK_DELAYED,true,"");trial(EVENT_IO_ERROR,false,"dqevent");
    trial(BUFFER_ENOENT,false,"dequeue_buffer");trial(BUFFER_EPIPE,false,"dequeue_buffer");
    trial(PTS_BAD,true,"");trial(LAST_OFFSET,true,"");trial(EMPTY_NONLAST_OFFSET,false,"empty_capture_not_last");
    trial(BAD_OFFSET,false,"capture_payload_bounds");trial(MIN32,true,"");trial(EVENT_INTERRUPTED,true,"");
    trial(POLL_LOST,false,"poll_device_lost");trial(RELEASE_REQBUF_FAIL,true,"");trial(CLOSE_FAIL,true,"");puts("ALL MOCK CASES PASSED: queue/state machine only, not hardware.");return 0;}
