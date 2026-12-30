/*
 * SPDX-License-Identifier: MIT
 * A narrow, transactional diagnostic for Pixel 4 Flame IMX363 rear-wide
 * on the F18 CAMSS graph. No proprietary camera ABI, direct MMIO, emitter,
 * firmware writes, IR, PAS, camera HAL restart, or persistent image data.
 */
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

#define ENT_MAX 64
#define GRAPH_LINK_MAX 512
#define PAD_MAX 8
#define BUFS 4
#define W 4032
#define H 3024
#define FRAME_MAX (24u * 1024u * 1024u)
#define COUNT 4
#define TYPE V4L2_BUF_TYPE_VIDEO_CAPTURE_MPLANE
#define ARRAY_LEN(x) (sizeof(x)/sizeof((x)[0]))

struct node {
 struct media_entity_desc ent;
 char path[64];
 int fd;
};
struct edge {
 struct media_link_desc saved;
 int changed;
};
struct state {
 int media, video, count, links, route[5], path[4];
 struct node e[ENT_MAX];
 struct edge l[GRAPH_LINK_MAX];
 struct v4l2_subdev_format save[4][PAD_MAX];
 int save_count[4], video_saved, video_changed, pattern_saved, pattern_changed;
 int frames, streaming, requested, cleanup_errors;
 int old_pattern;
 struct v4l2_format old_video;
 void *buf[BUFS];
 size_t len[BUFS];
};
static volatile sig_atomic_t stop;
static int cleaning;
static void sigstop(int sig) { (void)sig; stop=1; }
static int failure(const char *stage) {
 fprintf(stderr,"FAIL stage=%s errno=%d (%s)\n",stage,errno,strerror(errno));
 return -1;
}
static int need(int yes,const char *stage) {
 if (yes) return 0;
 errno=EINVAL;return failure(stage);
}
static int retry_ioctl(int fd,unsigned long op,void *arg) {
 if(stop && !cleaning){errno=EINTR;return -1;}
 int r;do r=ioctl(fd,op,arg);while(r<0 && errno==EINTR && !stop);
 return r;
}
static int read_small(const char *p,void *buf,size_t cap) {
 int fd=open(p,O_RDONLY|O_CLOEXEC);if(fd<0)return -1;
 ssize_t got=read(fd,buf,cap);int e=errno;close(fd);errno=e;
 return (int)got;
}
static const char *basename_part(const char *s) {
 const char *p=strrchr(s,'/');return p?p+1:s;
}
static int sensor_identity(const char *name) {
 unsigned bus=0;int n=0;
 if(sscanf(name,"imx363 %u-0010%n",&bus,&n)!=1 || n<=0 || name[n] || bus>9999)return 0;
 char p[256],target[256],comp[128];
 snprintf(p,sizeof(p),"/sys/bus/i2c/devices/%u-0010/of_node/compatible",bus);
 int count=read_small(p,comp,sizeof(comp));
 static const char exact[]="google,flame-imx363\0sony,imx363";
 if(count!=(int)sizeof(exact) || memcmp(comp,exact,sizeof(exact)))return 0;
 snprintf(p,sizeof(p),"/sys/bus/i2c/devices/%u-0010/driver",bus);
 ssize_t r=readlink(p,target,sizeof(target)-1);
 if(r<=0 || r>=(ssize_t)sizeof(target))return 0;
 target[r]='\0';return !strcmp(basename_part(target),"imx363");
}
static int find_path(struct node *n,int video) {
 int count=0;char p[64],sys[128],name[64];struct stat st;
 for(unsigned i=0;i<128;i++){
  snprintf(sys,sizeof(sys),"/sys/class/video4linux/%s%u/name",video?"video":"v4l-subdev",i);
  int len=read_small(sys,name,sizeof(name)-1);if(len<=0)continue;
  while(len>0 && (name[len-1]=='\n'||name[len-1]=='\r'))len--;
  name[len]='\0';
  if(strcmp(name,n->ent.name))continue;
  snprintf(p,sizeof(p),"/dev/%s%u",video?"video":"v4l-subdev",i);
  if(stat(p,&st)<0 || !S_ISCHR(st.st_mode))return failure("expected_char_device");
  if((n->ent.dev.major||n->ent.dev.minor) &&
    (major(st.st_rdev)!=n->ent.dev.major || minor(st.st_rdev)!=n->ent.dev.minor))
    return need(0,"media_entity_devnum_mismatch");
  snprintf(n->path,sizeof(n->path),"%s",p);count++;
 }
 return need(count==1,"unique_sysfs_devnode");
}
static int select_routes(struct state *s) {
 const char *names[]={NULL,"msm_csiphy3","msm_csid0","msm_vfe0_rdi0","msm_vfe0_video0"};
 const unsigned srcpad[]={0,1,1,1},dstpad[]={0,0,0,0};
 for(unsigned a=0;a<ARRAY_LEN(names);a++){
  int selected=-1;
  for(int i=0;i<s->count;i++){
   if(!(a==0?sensor_identity(s->e[i].ent.name):!strcmp(names[a],s->e[i].ent.name)))continue;
   if(selected!=-1)return need(0,"ambiguous_entity");
   selected=i;
  }
  if(need(selected!=-1,"rear_graph_entity")<0)return -1;
  s->route[a]=selected;
  if(find_path(&s->e[selected],a==4)<0)return -1;
 }
 for(unsigned a=0;a<ARRAY_LEN(srcpad);a++){
  int chosen=-1;
  for(int i=0;i<s->links;i++){
   struct media_link_desc *l=&s->l[i].saved;
   if(l->source.entity==s->e[s->route[a]].ent.id && l->source.index==srcpad[a] &&
      l->sink.entity==s->e[s->route[a+1]].ent.id && l->sink.index==dstpad[a]){
    if(chosen!=-1)return need(0,"duplicate_route_link");
    chosen=i;
   }
  }
  if(need(chosen!=-1,"missing_exact_link")<0)return -1;
  s->path[a]=chosen;
  unsigned flags=s->l[chosen].saved.flags;
  if(a==0||a==3){
   if(need((flags&(MEDIA_LNK_FL_IMMUTABLE|MEDIA_LNK_FL_ENABLED))==
    (MEDIA_LNK_FL_IMMUTABLE|MEDIA_LNK_FL_ENABLED),"immutable_endpoint_links")<0)return -1;
  }else if(need(!(flags&(MEDIA_LNK_FL_IMMUTABLE|MEDIA_LNK_FL_ENABLED)),"route_already_active")<0)return -1;
 }
 /* Refuse any preconfigured mutable link. Never reset or hijack another camera graph. */
 for(int i=0;i<s->links;i++){
  unsigned f=s->l[i].saved.flags;
  if((f&MEDIA_LNK_FL_ENABLED) && !(f&MEDIA_LNK_FL_IMMUTABLE))return need(0,"media_graph_busy");
 }
 return 0;
}
static int enum_graph(struct state *s) {
 struct media_device_info info={0};
 if(retry_ioctl(s->media,MEDIA_IOC_DEVICE_INFO,&info)<0)return failure("media_info");
 printf("media_driver=%.16s model=%.32s\n",info.driver,info.model);
 if(need(!strcmp(info.driver,"qcom-camss")&&!strcmp(info.model,"Qualcomm Camera Subsystem"),"media_driver")<0)return -1;
 uint32_t next=MEDIA_ENT_ID_FLAG_NEXT;
 while(s->count<ENT_MAX){
  struct node *n=&s->e[s->count];
  n->ent=(struct media_entity_desc){.id=next};
  if(retry_ioctl(s->media,MEDIA_IOC_ENUM_ENTITIES,&n->ent)<0){if(errno==EINVAL)break;return failure("enum_entities");}
  if(need(n->ent.pads<=PAD_MAX && n->ent.links<=GRAPH_LINK_MAX-s->links,"graph_bounds")<0)return -1;
  struct media_pad_desc pads[PAD_MAX]={0};
  struct media_link_desc links[GRAPH_LINK_MAX]={0};
  struct media_links_enum q={.entity=n->ent.id,.pads=pads,.links=links};
  if(retry_ioctl(s->media,MEDIA_IOC_ENUM_LINKS,&q)<0)return failure("enum_links");
  for(unsigned j=0;j<n->ent.links;j++)s->l[s->links++].saved=links[j];
  n->fd=-1;next=n->ent.id|MEDIA_ENT_ID_FLAG_NEXT;
  printf("entity=%s pads=%u links=%u\n",n->ent.name,n->ent.pads,n->ent.links);
  s->count++;
 }
 if(need(s->count<ENT_MAX,"graph_too_large")<0)return -1;
 return select_routes(s);
}
static int fmt_equal(const struct v4l2_mbus_framefmt *a,const struct v4l2_mbus_framefmt *b) {
 return a->width==b->width && a->height==b->height && a->code==b->code;
}
static uint32_t fourcc(uint32_t code) {
 switch(code) {
 case MEDIA_BUS_FMT_SRGGB10_1X10:return V4L2_PIX_FMT_SRGGB10P;
 case MEDIA_BUS_FMT_SGRBG10_1X10:return V4L2_PIX_FMT_SGRBG10P;
 case MEDIA_BUS_FMT_SGBRG10_1X10:return V4L2_PIX_FMT_SGBRG10P;
 case MEDIA_BUS_FMT_SBGGR10_1X10:return V4L2_PIX_FMT_SBGGR10P;
 default:return 0;
 }
}
static int init_formats(struct state *s, int pattern, uint32_t *fcc) {
 struct v4l2_subdev_format f={.which=V4L2_SUBDEV_FORMAT_ACTIVE,.pad=0};
 struct v4l2_mbus_framefmt want;
 for(int i=0;i<4;i++){
  struct node *n=&s->e[s->route[i]];
  n->fd=open(n->path,O_RDWR|O_CLOEXEC);
  if(n->fd<0)return failure("open_selected_subdev");
  const int n_pads[]={1,2,5,2};
  if(need(n->ent.pads==n_pads[i],"selected_pad_count")<0)return -1;
  for(int j=0;j<n_pads[i];j++){
   f=(struct v4l2_subdev_format){.which=V4L2_SUBDEV_FORMAT_ACTIVE,.pad=(uint32_t)j};
   if(retry_ioctl(n->fd,VIDIOC_SUBDEV_G_FMT,&f)<0)return failure("save_pad_format");
   s->save[i][j]=f;
  }
 }
 want=s->save[0][0].format;
 want.width=W;want.height=H;
 *fcc=fourcc(want.code);
 if(need(*fcc!=0,"sensor_RAW10_code")<0)return -1;
 for(int i=0;i<4;i++){
  struct node *n=&s->e[s->route[i]];
  /* Setting a sink can propagate immediately to source; restore BOTH even if second call fails. */
  s->save_count[i]=n->ent.pads;
  for(int j=0;j<(i==0?1:2);j++){
   f=(struct v4l2_subdev_format){.which=V4L2_SUBDEV_FORMAT_ACTIVE,.pad=(uint32_t)j,.format=want};
   if(retry_ioctl(n->fd,VIDIOC_SUBDEV_S_FMT,&f)<0)return failure("configure_pad_format");
   if(need(fmt_equal(&want,&f.format),"pad_format_exact")<0)return -1;
   printf("pad=%s:%d width=%u height=%u code=0x%x\n",n->ent.name,j,f.format.width,f.format.height,f.format.code);
  }
 }
 struct v4l2_control c={.id=V4L2_CID_TEST_PATTERN};
 int fd=s->e[s->route[0]].fd;
 if(retry_ioctl(fd,VIDIOC_G_CTRL,&c)<0)return failure("get_test_pattern");
 s->old_pattern=c.value;s->pattern_saved=1;
 c.value=pattern;
 s->pattern_changed=1;
 if(retry_ioctl(fd,VIDIOC_S_CTRL,&c)<0)return failure("set_test_pattern");
 c.value=-1;
 if(retry_ioctl(fd,VIDIOC_G_CTRL,&c)<0 || need(c.value==pattern,"verify_test_pattern")<0)return failure("verify_test_pattern");
 return 0;
}
static int connect_links(struct state *s) {
 for(int i=1;i<=2;i++){
  struct edge *edge=&s->l[s->path[i]];struct media_link_desc l=edge->saved;
  l.flags|=MEDIA_LNK_FL_ENABLED;
  if(retry_ioctl(s->media,MEDIA_IOC_SETUP_LINK,&l)<0)return failure("enable_selected_link");
  edge->changed=1;
 }
 return 0;
}
static int queuebuf(struct state *s,unsigned int i) {
 struct v4l2_plane p={0};struct v4l2_buffer b={.index=i,.type=TYPE,.memory=V4L2_MEMORY_MMAP,.length=1,.m.planes=&p};
 p.length=(uint32_t)s->len[i];return retry_ioctl(s->video,VIDIOC_QBUF,&b);
}
static int capture(struct state *s,int pattern) {
 uint32_t fcc;
 if(init_formats(s,pattern,&fcc)<0 || connect_links(s)<0)return -1;
 s->video=open(s->e[s->route[4]].path,O_RDWR|O_CLOEXEC|O_NONBLOCK);
 if(s->video<0)return failure("open_selected_video");
 struct v4l2_capability c={0};
 if(retry_ioctl(s->video,VIDIOC_QUERYCAP,&c)<0)return failure("querycap");
 if(need(!strcmp((char*)c.driver,"qcom-camss") &&
   (c.device_caps&(V4L2_CAP_VIDEO_CAPTURE_MPLANE|V4L2_CAP_STREAMING))==
   (V4L2_CAP_VIDEO_CAPTURE_MPLANE|V4L2_CAP_STREAMING),"video_capture_capabilities")<0)return -1;
 s->old_video=(struct v4l2_format){.type=TYPE};
 if(retry_ioctl(s->video,VIDIOC_G_FMT,&s->old_video)<0)return failure("save_video_format");
 s->video_saved=1;
 struct v4l2_format fmt={.type=TYPE};
 fmt.fmt.pix_mp.width=W;fmt.fmt.pix_mp.height=H;fmt.fmt.pix_mp.pixelformat=fcc;fmt.fmt.pix_mp.field=V4L2_FIELD_NONE;
 s->video_changed=1;
 if(retry_ioctl(s->video,VIDIOC_S_FMT,&fmt)<0)return failure("set_video_format");
 struct v4l2_pix_format_mplane *p=&fmt.fmt.pix_mp;
 if(need(p->width==W && p->height==H && p->pixelformat==fcc && p->num_planes==1 &&
    p->plane_fmt[0].bytesperline>=(W*10/8) && p->plane_fmt[0].bytesperline<=FRAME_MAX/H &&
    p->plane_fmt[0].sizeimage>=(uint64_t)p->plane_fmt[0].bytesperline*H &&
    p->plane_fmt[0].sizeimage<=FRAME_MAX,"RAW10_video_format")<0)return -1;
 printf("format=%c%c%c%c %ux%u stride=%u bytes=%u pattern=%d\n",
  (char)fcc,(char)(fcc>>8),(char)(fcc>>16),(char)(fcc>>24),p->width,p->height,p->plane_fmt[0].bytesperline,p->plane_fmt[0].sizeimage,pattern);
 struct v4l2_requestbuffers req={.type=TYPE,.memory=V4L2_MEMORY_MMAP,.count=BUFS};
 if(retry_ioctl(s->video,VIDIOC_REQBUFS,&req)<0)return failure("request_buffers");
 s->requested=1;
 if(need(req.count>=2&&req.count<=BUFS,"bounded_buffer_count")<0)return -1;
 for(unsigned i=0;i<req.count;i++){
  struct v4l2_plane plane={0};struct v4l2_buffer b={.type=TYPE,.memory=V4L2_MEMORY_MMAP,.index=i,.length=1,.m.planes=&plane};
  if(retry_ioctl(s->video,VIDIOC_QUERYBUF,&b)<0)return failure("query_buffer");
  if(need(plane.length>=p->plane_fmt[0].sizeimage && plane.length<=FRAME_MAX,"bounded_buffer_length")<0)return -1;
  s->len[i]=plane.length;
  s->buf[i]=mmap(NULL,plane.length,PROT_READ|PROT_WRITE,MAP_SHARED,s->video,plane.m.mem_offset);
  if(s->buf[i]==MAP_FAILED){s->buf[i]=NULL;return failure("map_buffer");}
  if(queuebuf(s,i)<0)return failure("queue_buffer");
 }
 enum v4l2_buf_type type=TYPE;
 if(stop){errno=EINTR;return failure("interrupt_before_capture");}
 if(retry_ioctl(s->video,VIDIOC_STREAMON,&type)<0)return failure("stream_on");
 s->streaming=1;
 uint32_t prev_seq=0;
 for(int k=0;k<COUNT;k++){
  struct pollfd f={.fd=s->video,.events=POLLIN|POLLPRI};
  if(stop){errno=EINTR;return failure("interrupt_capture");}
  int r=poll(&f,1,2500);
  if(r<=0){if(r==0)errno=ETIMEDOUT;return failure("frame_poll");}
  if(need(!(f.revents&(POLLERR|POLLHUP|POLLNVAL))&&(f.revents&POLLIN),"frame_poll_events")<0)return -1;
  struct v4l2_plane pl={0};struct v4l2_buffer b={.type=TYPE,.memory=V4L2_MEMORY_MMAP,.length=1,.m.planes=&pl};
  if(retry_ioctl(s->video,VIDIOC_DQBUF,&b)<0)return failure("dequeue_frame");
  if(need(b.index<req.count && !(b.flags&V4L2_BUF_FLAG_ERROR) && pl.data_offset<=pl.bytesused &&
    pl.bytesused<=s->len[b.index] && pl.bytesused-pl.data_offset>=p->plane_fmt[0].sizeimage,"frame_bounds")<0)return -1;
  uint32_t delta=b.sequence-prev_seq;
  if(k&&need(delta>0&&delta<UINT32_C(0x80000000),"frame_sequence_forward")<0)return -1;
  prev_seq=b.sequence;
  const uint8_t *data=(const uint8_t*)s->buf[b.index]+pl.data_offset;
  size_t nonzero=0,quadrants[4]={0};unsigned min=255,max=0;
  uint64_t hash=UINT64_C(14695981039346656037);
  /* Only valid RAW10 pixel bytes, not alignment padding; do not write image contents. */
  for(unsigned y=0;y<H;y++)for(unsigned x=0;x<W*10/8;x++){
   unsigned v=data[(size_t)y*p->plane_fmt[0].bytesperline+x];hash=(hash^v)*UINT64_C(1099511628211);nonzero+=v!=0;quadrants[y/(H/4)]+=v!=0;
   if(v<min)min=v;
   if(v>max)max=v;
  }
  printf("frame=%d sequence=%u bytes=%u nonzero=%zu sections=%zu,%zu,%zu,%zu min=%u max=%u fnv1a64=%016" PRIx64 "\n",
   k+1,b.sequence,pl.bytesused,nonzero,quadrants[0],quadrants[1],quadrants[2],quadrants[3],min,max,hash);
  const size_t minimum=(size_t)W*10/8*(H/4)/1000;
  if(need(quadrants[0]>=minimum && quadrants[1]>=minimum && quadrants[2]>=minimum && quadrants[3]>=minimum && max>min,"nonuniform_frame")<0)return -1;
  s->frames++;
  if(queuebuf(s,b.index)<0)return failure("requeue_frame");
 }
 return 0;
}
static void cleanup(struct state *s) {
 cleaning=1;
 if(s->video>=0){
  int off_failed=0;
  if(s->streaming){enum v4l2_buf_type type=TYPE;if(retry_ioctl(s->video,VIDIOC_STREAMOFF,&type)<0){failure("cleanup_stream_off");s->cleanup_errors++;off_failed=1;}}
  for(int i=0;i<BUFS;i++)if(s->buf[i])if(munmap(s->buf[i],s->len[i])<0){failure("cleanup_unmap");s->cleanup_errors++;}
  /* Do not issue buffer/format mutations to a queue which might still be streaming. Close releases it. */
  if(s->requested&&!off_failed){struct v4l2_requestbuffers req={.type=TYPE,.memory=V4L2_MEMORY_MMAP,.count=0};
   if(retry_ioctl(s->video,VIDIOC_REQBUFS,&req)<0){failure("cleanup_buffers");s->cleanup_errors++;}}
  if(!off_failed&&s->video_changed&&s->video_saved&&retry_ioctl(s->video,VIDIOC_S_FMT,&s->old_video)<0){failure("cleanup_video_format");s->cleanup_errors++;}
  if(close(s->video)<0){failure("cleanup_video_close");s->cleanup_errors++;}
  s->video=-1;
 }
 if(s->pattern_changed&&s->pattern_saved){
  struct v4l2_control c={.id=V4L2_CID_TEST_PATTERN,.value=s->old_pattern};
  if(retry_ioctl(s->e[s->route[0]].fd,VIDIOC_S_CTRL,&c)<0){failure("cleanup_test_pattern");s->cleanup_errors++;}
 }
 for(int i=2;i>=1;i--){
  struct edge *edge=&s->l[s->path[i]];
  if(edge->changed && retry_ioctl(s->media,MEDIA_IOC_SETUP_LINK,&edge->saved)<0){failure("cleanup_selected_link");s->cleanup_errors++;}
 }
 for(int i=0;i<4;i++){
  struct node *n=&s->e[s->route[i]];
  for(int j=0;j<s->save_count[i];j++) {
   struct v4l2_subdev_format f=s->save[i][j];
   if(retry_ioctl(n->fd,VIDIOC_SUBDEV_S_FMT,&f)<0 || !fmt_equal(&s->save[i][j].format,&f.format) ||
   f.format.field!=s->save[i][j].format.field || f.format.colorspace!=s->save[i][j].format.colorspace ||
   f.format.ycbcr_enc!=s->save[i][j].format.ycbcr_enc || f.format.quantization!=s->save[i][j].format.quantization ||
   f.format.xfer_func!=s->save[i][j].format.xfer_func){failure("cleanup_pad_format");s->cleanup_errors++;}
  }
 }
 for(int i=0;i<s->count;i++)if(s->e[i].fd>=0)close(s->e[i].fd);
 if(s->media>=0)close(s->media);
 printf("cleanup=%s errors=%d\n",s->cleanup_errors?"FAILED_STOP":"PASS",s->cleanup_errors);
}
int main(int argc,char **argv) {
 setvbuf(stdout,NULL,_IONBF,0);setvbuf(stderr,NULL,_IONBF,0);
 int inspect=argc==2&&!strcmp(argv[1],"inspect"),pattern=argc==2&&!strcmp(argv[1],"pattern"),real=argc==2&&!strcmp(argv[1],"capture");
 if(!inspect&&!pattern&&!real){fputs("Usage: flame-rear-raw inspect|pattern|capture\n",stderr);return 2;}
 struct sigaction sa={.sa_handler=sigstop};sigemptyset(&sa.sa_mask);
 sigaction(SIGTERM,&sa,NULL);sigaction(SIGINT,&sa,NULL);
 struct state *s=calloc(1,sizeof(*s));if(!s)return 2;
 s->media=-1;s->video=-1;
 for(int i=0;i<4;i++)s->path[i]=0;
 for(int i=0;i<ENT_MAX;i++)s->e[i].fd=-1;
 s->media=open("/dev/media0",(inspect?O_RDONLY:O_RDWR)|O_CLOEXEC);
 int r=s->media<0?failure("open_media0"):enum_graph(s);
 if(r==0){
  for(int i=0;i<5;i++)printf("route=%s %s\n",s->e[s->route[i]].ent.name,s->e[s->route[i]].path);
  if(!inspect)r=capture(s,pattern?2:0);
 }
 cleanup(s);
 if(!r&&!s->cleanup_errors&&!stop&&(inspect||s->frames==COUNT)){
  printf("RESULT=%s\n",inspect?"REAR_GRAPH_PASS":pattern?"PATTERN_RAW10_PASS":"OPTICAL_RAW10_PASS");
  free(s);return 0;
 }
 puts("RESULT=FAIL_STOP_DO_NOT_RETRY");free(s);return 1;
}
