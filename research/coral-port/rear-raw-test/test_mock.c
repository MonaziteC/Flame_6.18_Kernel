/* Host-only fault injection for the exact diagnostic source. Does not open a device. */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <inttypes.h>
#include <linux/media.h>
#include <linux/media-bus-format.h>
#include <linux/v4l2-subdev.h>
#include <linux/videodev2.h>
#include <poll.h>
#include <signal.h>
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
#include <stdarg.h>
#include <assert.h>
static int mopen(const char*,int,...);
static int mclose(int);
static ssize_t mread(int,void*,size_t);
static ssize_t mreadlink(const char*,char*,size_t);
static int mstat(const char*,struct stat*);
static int mctl(int,unsigned long,...);
static void *mmap_test(void*,size_t,int,int,int,off_t);
static int munmap_test(void*,size_t);
static int mpoll(struct pollfd*,nfds_t,int);
#define open(...) mopen(__VA_ARGS__)
#define read(...) mread(__VA_ARGS__)
#define readlink(...) mreadlink(__VA_ARGS__)
#define close(...) mclose(__VA_ARGS__)
#define stat(...) mstat(__VA_ARGS__)
#define ioctl(...) mctl(__VA_ARGS__)
#define mmap(...) mmap_test(__VA_ARGS__)
#define munmap(...) munmap_test(__VA_ARGS__)
#define poll(...) mpoll(__VA_ARGS__)
#define main real_main
#include "flame_rear_raw.c"
#undef main

static const char *entity_names[]={"imx363 5-0010","msm_csiphy3","msm_csid0","msm_vfe0_rdi0","msm_vfe0_video0"};
static const int device_indices[]={24,3,4,8,0}, pads_count[]={1,2,5,2,1};
static struct v4l2_mbus_framefmt current[4][PAD_MAX], original[4][PAD_MAX];
static int flags[4],opened,ctrl,mutations,mutfail,failpoll,failflags,failbytes,failcleanup,failzero,failsection,failsequence,frames,streaming,requested,mapped,reqcount,unrelated,unknown;
static struct v4l2_format oldvideo,curvideo;
static int bad(int er){errno=er;return -1;}
static int entity_for_node(const char *p) {
 char name[64];
 for(int i=0;i<5;i++){
  snprintf(name,sizeof(name),"/dev/%s%d",i==4?"video":"v4l-subdev",device_indices[i]);
  if(!strcmp(name,p))return i;
 }
 return -1;
}
static int mopen(const char *p,int f,...) {
 (void)f;
 if(!strcmp(p,"/dev/media0")){opened++;return 10;}
 int i=entity_for_node(p);if(i>=0){opened++;return 20+i;}
 if(!strcmp(p,"/sys/bus/i2c/devices/5-0010/of_node/compatible")){opened++;return 40;}
 char q[128];
 for(i=0;i<5;i++){
  snprintf(q,sizeof(q),"/sys/class/video4linux/%s%d/name",i==4?"video":"v4l-subdev",device_indices[i]);
  if(!strcmp(p,q)){opened++;return 50+i;}
 }
 return bad(ENOENT);
}
static int mclose(int fd) {
 if(fd==24){streaming=0;requested=0;}
 opened--;return 0;
}
static ssize_t mread(int fd,void *p,size_t n) {
 static const char good[]="google,flame-imx363\0sony,imx363",badcomp[]="sony,imx363";
 if(fd==40){const char *v=unknown?badcomp:good;size_t z=unknown?sizeof(badcomp):sizeof(good);assert(n>=z);memcpy(p,v,z);return z;}
 if(fd>=50&&fd<55){int len=snprintf(p,n,"%s\n",entity_names[fd-50]);assert(len<(int)n);return len;}
 return bad(EBADF);
}
static ssize_t mreadlink(const char *p,char *b,size_t n) {
 if(strcmp(p,"/sys/bus/i2c/devices/5-0010/driver"))return bad(ENOENT);
 const char *v="../../bus/i2c/drivers/imx363";size_t z=strlen(v);assert(n>=z);memcpy(b,v,z);return z;
}
static int mstat(const char *p,struct stat *st) {
 int i=entity_for_node(p);if(i<0)return bad(ENOENT);
 memset(st,0,sizeof(*st));st->st_mode=S_IFCHR|0600;st->st_rdev=makedev(81,i);return 0;
}
static int mut(void){assert(!streaming || cleaning);if(!cleaning && mutfail && ++mutations==mutfail)return bad(EIO);return 0;}
static struct media_link_desc linkdesc(int i) {
 return (struct media_link_desc){.source={.entity=100+i,.index=(i==0?0:1),.flags=MEDIA_PAD_FL_SOURCE},.sink={.entity=101+i,.index=0,.flags=MEDIA_PAD_FL_SINK},.flags=flags[i]};
}
static int mctl(int fd,unsigned long op,...) {
 va_list ap;va_start(ap,op);void *a=va_arg(ap,void*);va_end(ap);
 if(fd==10){
  if(op==MEDIA_IOC_DEVICE_INFO){struct media_device_info *d=a;strcpy(d->driver,"qcom-camss");strcpy(d->model,"Qualcomm Camera Subsystem");return 0;}
  if(op==MEDIA_IOC_ENUM_ENTITIES){struct media_entity_desc *e=a;int idx=e->id==MEDIA_ENT_ID_FLAG_NEXT?100:(int)(e->id&~MEDIA_ENT_ID_FLAG_NEXT)+1;
   if(idx>=105)return bad(EINVAL);
   int i=idx-100;*e=(struct media_entity_desc){.id=idx,.pads=pads_count[i],.links=(i<4?1:0),.dev={81,(uint32_t)i}};strcpy(e->name,entity_names[i]);return 0;}
  if(op==MEDIA_IOC_ENUM_LINKS){struct media_links_enum *e=a;int idx=e->entity-100;if(idx<4)e->links[0]=linkdesc(idx);return 0;}
  if(op==MEDIA_IOC_SETUP_LINK){struct media_link_desc *l=a;int idx=l->source.entity-100;
   assert(idx==1||idx==2);assert(l->source.index==1&&l->sink.index==0&&l->sink.entity==101+(unsigned)idx);
   assert(!streaming);
   if(mut()<0)return -1;flags[idx]=(int)l->flags;return 0;}
 }
 if(fd>=20&&fd<24){
  int i=fd-20;
  if(op==VIDIOC_SUBDEV_G_FMT){struct v4l2_subdev_format *f=a;f->format=current[i][f->pad];return 0;}
  if(op==VIDIOC_SUBDEV_S_FMT){struct v4l2_subdev_format *f=a;
   if(mut()<0)return -1;assert((int)f->pad<pads_count[i]);
   current[i][f->pad]=f->format;
   if(f->pad==0)for(int j=1;j<pads_count[i];j++)current[i][j]=f->format;
   return 0;}
  if(op==VIDIOC_G_CTRL){struct v4l2_control *c=a;assert(i==0&&c->id==V4L2_CID_TEST_PATTERN);c->value=ctrl;return 0;}
  if(op==VIDIOC_S_CTRL){struct v4l2_control *c=a;assert(i==0&&c->id==V4L2_CID_TEST_PATTERN);if(mut()<0)return -1;ctrl=c->value;return 0;}
 }
 if(fd==24){
  if(op==VIDIOC_QUERYCAP){struct v4l2_capability *c=a;strcpy((char*)c->driver,"qcom-camss");c->device_caps=V4L2_CAP_VIDEO_CAPTURE_MPLANE|V4L2_CAP_STREAMING;return 0;}
  if(op==VIDIOC_G_FMT){*(struct v4l2_format*)a=curvideo;return 0;}
  if(op==VIDIOC_S_FMT){struct v4l2_format *f=a;if(mut()<0)return -1;
   if(!cleaning){f->fmt.pix_mp.num_planes=1;f->fmt.pix_mp.plane_fmt[0].bytesperline=W*10/8;f->fmt.pix_mp.plane_fmt[0].sizeimage=W*10/8*H;}
   curvideo=*f;return 0;}
  if(op==VIDIOC_REQBUFS){struct v4l2_requestbuffers *r=a;if(r->count){if(mut()<0)return -1;requested=1;reqcount=r->count;}else{requested=0;reqcount=0;}return 0;}
  if(op==VIDIOC_QUERYBUF){struct v4l2_buffer *b=a;b->m.planes[0].length=W*10/8*H;b->m.planes[0].m.mem_offset=b->index;return 0;}
  if(op==VIDIOC_QBUF){struct v4l2_buffer *b=a;assert((int)b->index<reqcount);if(!streaming&&mut()<0)return -1;return 0;}
  if(op==VIDIOC_STREAMON){assert(!streaming&&requested&&flags[1]&&flags[2]);if(mut()<0)return -1;streaming=1;return 0;}
  if(op==VIDIOC_DQBUF){struct v4l2_buffer *b=a;assert(streaming);b->index=frames%reqcount;b->sequence=failsequence?0:frames;frames++;b->flags=failflags?V4L2_BUF_FLAG_ERROR:0;b->m.planes[0].bytesused=failbytes?1:W*10/8*H;return 0;}
  if(op==VIDIOC_STREAMOFF){assert(streaming);if(failcleanup)return bad(EIO);streaming=0;return 0;}
 }
 return bad(ENOTTY);
}
static void *mmap_test(void *a,size_t n,int p,int shared,int fd,off_t off){
 (void)a;(void)p;(void)shared;(void)off;assert(fd==24&&requested);void *v=calloc(1,n);
 if(!v)return MAP_FAILED;
 for(int y=0;y<H&&!failzero;y++)if(!failsection||y<H/2)memset((char*)v+(size_t)y*W*10/8,13,32);mapped++;return v;
}
static int munmap_test(void *p,size_t n){assert(n>0);mapped--;free(p);return 0;}
static int mpoll(struct pollfd *p,nfds_t n,int t){assert(n==1&&t==2500&&streaming);if(failpoll)return 0;p->revents=POLLIN;return 1;}
static void reset(void) {
 stop=0;cleaning=0;flags[0]=flags[3]=MEDIA_LNK_FL_IMMUTABLE|MEDIA_LNK_FL_ENABLED;flags[1]=flags[2]=0;
 opened=ctrl=mutations=mutfail=failpoll=failflags=failbytes=failcleanup=failzero=failsection=failsequence=frames=streaming=requested=mapped=reqcount=unrelated=unknown=0;
 memset(current,0,sizeof(current));
 for(int i=0;i<4;i++)for(int j=0;j<pads_count[i];j++)current[i][j]=(struct v4l2_mbus_framefmt){.width=640,.height=480,.code=i==0?MEDIA_BUS_FMT_SRGGB10_1X10:MEDIA_BUS_FMT_UYVY8_1X16};
 memcpy(original,current,sizeof(current));
 oldvideo=(struct v4l2_format){.type=TYPE};oldvideo.fmt.pix_mp.width=640;oldvideo.fmt.pix_mp.height=480;oldvideo.fmt.pix_mp.pixelformat=V4L2_PIX_FMT_UYVY;
 curvideo=oldvideo;
}
static void cleancheck(void) {
 assert(!opened&&!streaming&&!requested&&!mapped);
 assert(!flags[1]&&!flags[2]&&!ctrl);
 assert(!memcmp(current,original,sizeof(current)));
 assert(!memcmp(&curvideo,&oldvideo,sizeof(curvideo)));
}
int main(void) {
 char* argv[]={"test","pattern",NULL};
 reset();assert(real_main(2,argv)==0);assert(frames==4);cleancheck();int cases=1;
 for(int i=1;i<=17;i++){reset();mutfail=i;assert(real_main(2,argv)==1);assert(mutations==i);cleancheck();cases++;}
 reset();failpoll=1;assert(real_main(2,argv)==1);cleancheck();cases++;
 reset();failflags=1;assert(real_main(2,argv)==1);cleancheck();cases++;
 reset();failbytes=1;assert(real_main(2,argv)==1);cleancheck();cases++;
 reset();failzero=1;assert(real_main(2,argv)==1);cleancheck();cases++;
 reset();failsection=1;assert(real_main(2,argv)==1);cleancheck();cases++;
 reset();failsequence=1;assert(real_main(2,argv)==1);cleancheck();cases++;
 reset();unknown=1;assert(real_main(2,argv)==1);cleancheck();cases++;
 reset();flags[2]=MEDIA_LNK_FL_ENABLED;assert(real_main(2,argv)==1&&flags[2]==MEDIA_LNK_FL_ENABLED&&!opened);cases++;
 reset();failcleanup=1;assert(real_main(2,argv)==1&&!opened&&!streaming&&!requested&&!mapped&&!flags[1]&&!flags[2]&&!ctrl);cases++;
 reset();argv[1]="inspect";assert(real_main(2,argv)==0&&!frames);cleancheck();cases++;
 printf("PASS %d cases: capture, mutation unwind, timeout, ERROR/short frame, mismatched board, preexisting link untouched, no-write inspect\n",cases);
 return 0;
}
