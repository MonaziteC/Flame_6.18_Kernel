/* SPDX-License-Identifier: GPL-2.0-only
 * Root-only native nonsecure encoder qualification. Never advertises a codec or
 * starts Android MediaCodec. Exactly one codec/geometry/session per invocation.
 */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <linux/videodev2.h>
#include <poll.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <time.h>
#include <unistd.h>
#define FRAMES 24
#define MAX_BUFS 32
#define INPUT V4L2_BUF_TYPE_VIDEO_OUTPUT_MPLANE
#define OUTPUT V4L2_BUF_TYPE_VIDEO_CAPTURE_MPLANE
struct mapped { unsigned char *p; size_t n; int active, eos; };
struct pool { struct mapped m[MAX_BUFS]; unsigned n,type; int streaming; };
static int fd=-1, bad=0;
static int ioctl_e(unsigned long cmd,void *arg) { int r; do {r=ioctl(fd,cmd,arg);} while(r<0 && errno==EINTR);return r; }
static int ctl(unsigned id,int val) {struct v4l2_control c={.id=id,.value=val}; if(ioctl_e(VIDIOC_S_CTRL,&c)<0) return -1; return c.value==val?0:-1;}
static unsigned alignu(unsigned x,unsigned a){return (x+a-1)&~(a-1);}
static uint64_t ms(void){struct timespec t;if(clock_gettime(CLOCK_MONOTONIC,&t))return 0;return (uint64_t)t.tv_sec*1000+t.tv_nsec/1000000;}
static int failure(const char *where){fprintf(stderr,"FAIL %s errno=%d (%s)\n",where,errno,strerror(errno));bad=1;return -1;}
static int formats(unsigned typ,unsigned pix,unsigned w,unsigned h,struct v4l2_format *f){
 memset(f,0,sizeof(*f));f->type=typ;f->fmt.pix_mp.width=w;f->fmt.pix_mp.height=h;f->fmt.pix_mp.pixelformat=pix;f->fmt.pix_mp.field=V4L2_FIELD_NONE;
 if(ioctl_e(VIDIOC_S_FMT,f)<0)return -1;
 return(f->fmt.pix_mp.width==w && f->fmt.pix_mp.height==h && f->fmt.pix_mp.pixelformat==pix && f->fmt.pix_mp.num_planes==1)?0:-1;
}
static int map_pool(struct pool *p,unsigned typ){
 struct v4l2_requestbuffers req={.count=8,.type=typ,.memory=V4L2_MEMORY_MMAP};
 p->type=typ;
 if(ioctl_e(VIDIOC_REQBUFS,&req)<0||req.count<4||req.count>MAX_BUFS)return -1;
 p->n=req.count;
 for(unsigned i=0;i<p->n;i++){
  struct v4l2_plane pl={0};struct v4l2_buffer b={.type=typ,.memory=V4L2_MEMORY_MMAP,.index=i,.length=1,.m.planes=&pl};
  if(ioctl_e(VIDIOC_QUERYBUF,&b)<0||b.length!=1||!pl.length||pl.length>8*1024*1024)return -1;
  void *q=mmap(NULL,pl.length,PROT_READ|PROT_WRITE,MAP_SHARED,fd,pl.m.mem_offset);if(q==MAP_FAILED)return -1;
  p->m[i]=(struct mapped){.p=q,.n=pl.length}; 
 }
 return 0;
}
static int stream_on(struct pool*p){unsigned type=p->type;if(ioctl_e(VIDIOC_STREAMON,&type)<0)return -1;p->streaming=1;return 0;}
static int queue(struct pool*p,unsigned idx,unsigned payload,uint64_t pts,int eos){
 if(idx>=p->n||p->m[idx].active||payload>p->m[idx].n)return -1;
 struct v4l2_plane pl={.bytesused=payload,.length=p->m[idx].n};
 struct v4l2_buffer b={.type=p->type,.memory=V4L2_MEMORY_MMAP,.index=idx,.length=1,.m.planes=&pl,.field=V4L2_FIELD_NONE};
 b.timestamp.tv_sec=pts/1000000;b.timestamp.tv_usec=pts%1000000;
 if(ioctl_e(VIDIOC_QBUF,&b)<0)return -1;
 p->m[idx].active=1;p->m[idx].eos=eos;return 0;
}
static int dequeue(struct pool*p,struct v4l2_buffer*b,struct v4l2_plane*pl){
 memset(b,0,sizeof(*b));memset(pl,0,sizeof(*pl));b->type=p->type;b->memory=V4L2_MEMORY_MMAP;b->length=1;b->m.planes=pl;
 if(ioctl_e(VIDIOC_DQBUF,b)<0)return errno==EAGAIN?0:-1;
 if(b->index>=p->n||!p->m[b->index].active||b->flags&V4L2_BUF_FLAG_ERROR||pl->data_offset>pl->bytesused||pl->bytesused>p->m[b->index].n)return -1;
 p->m[b->index].active=0;return 1;
}
static uint64_t pts(unsigned i){return 1000000 + 33333*(uint64_t)i;}
static void pattern(struct mapped*m,unsigned w,unsigned h,unsigned stride,unsigned f){
 unsigned scan=alignu(h,32),chroma=alignu((h+1)/2,16);
 memset(m->p,0,m->n);memset(m->p+stride*scan,128,stride*chroma);
 for(unsigned y=0;y<h;y++)for(unsigned x=0;x<w;x++)
  m->p[y*stride+x]=(unsigned char)(48+((x>=w/2)?64:0)+((y>=h/2)?40:0)+3*f);
 for(unsigned y=0;y<h/2;y++)for(unsigned x=0;x<w;x+=2){
  m->p[stride*scan+y*stride+x]=(unsigned char)(96+(x>=w/2?48:0));
  m->p[stride*scan+y*stride+x+1]=(unsigned char)(96+(y>=h/4?48:0));
 }
}
static int nals(const unsigned char*p,size_t n,int hevc,unsigned *sets){
 int vcl=0;size_t i=0;int found=0;
 while(i+3<n){
  if(p[i]||p[i+1]||(p[i+2]!=1 && (p[i+2]||i+4>=n||p[i+3]!=1))){i++;continue;}
  size_t j=i+(p[i+2]==1?3:4); if(j>=n)break; unsigned t=hevc?(p[j]>>1)&63:p[j]&31;found=1;
  if(hevc){if(t<=31)vcl=1;if(t==32)*sets|=1;if(t==33)*sets|=2;if(t==34)*sets|=4;}
  else{if(t>=1&&t<=5)vcl=1;if(t==7)*sets|=2;if(t==8)*sets|=4;}
  i=j+1;
 }
 return found?vcl:-1;
}
static int cleanup(struct pool*p){
 int rc=0;
 if(p->streaming){unsigned type=p->type;if(ioctl_e(VIDIOC_STREAMOFF,&type)<0){failure("STREAMOFF");rc=-1;}p->streaming=0;}
 for(unsigned i=0;i<p->n;i++)if(p->m[i].p){if(munmap(p->m[i].p,p->m[i].n))rc=-1;p->m[i].p=NULL;}
 if(p->n){struct v4l2_requestbuffers r={.count=0,.type=p->type,.memory=V4L2_MEMORY_MMAP};if(ioctl_e(VIDIOC_REQBUFS,&r)<0){failure("REQBUFS0");rc=-1;}}
 return rc;
}
int main(int argc,char **argv){
 struct pool in={0},out={0};struct v4l2_format fi,fo;
 unsigned w=0,h=0,hevc=0,codec=0,submitted=0,returned=0,coded=0,seen=0,sets=0,eos=0,eos_returned=0,rawsize=0,stride=0;
 uint64_t deadline;FILE *bitstream=NULL;
 if(argc!=6||strcmp(argv[1],"--reviewed-native")||getuid()!=0||strncmp(argv[2],"/dev/video",10)||strspn(argv[2]+10,"0123456789")!=strlen(argv[2]+10)||!argv[2][10]){
  fprintf(stderr,"Usage root: %s --reviewed-native /dev/videoN avc|hevc 640x480|1280x720 /data/local/tmp/unique-output.es\n",argv[0]);return 2;
 }
 if(!strcmp(argv[3],"hevc")){hevc=1;codec=V4L2_PIX_FMT_HEVC;}else if(!strcmp(argv[3],"avc"))codec=V4L2_PIX_FMT_H264;else return 2;
 if(!strcmp(argv[4],"640x480")){w=640;h=480;}else if(!strcmp(argv[4],"1280x720")){w=1280;h=720;}else return 2;
 fd=open(argv[2],O_RDWR|O_NONBLOCK|O_CLOEXEC);if(fd<0){failure("open");goto done;}
 struct v4l2_capability cap={0};if(ioctl_e(VIDIOC_QUERYCAP,&cap)<0||strcmp((char*)cap.driver,"qcom-venus")||strcmp((char*)cap.card,"Qualcomm Venus video encoder")||!(cap.device_caps&V4L2_CAP_VIDEO_M2M_MPLANE)||!(cap.device_caps&V4L2_CAP_STREAMING)){failure("identity");goto done;}
 printf("BEGIN codec=%s geometry=%ux%u fps=30 frames=%d\n",argv[3],w,h,FRAMES);fflush(stdout);
 if(formats(OUTPUT,codec,w,h,&fo)||formats(INPUT,V4L2_PIX_FMT_NV12,w,h,&fi)){failure("S_FMT");goto done;}
 struct v4l2_streamparm parms={.type=INPUT};parms.parm.output.timeperframe.numerator=1;parms.parm.output.timeperframe.denominator=30;
 if(ioctl_e(VIDIOC_S_PARM,&parms)<0||parms.parm.output.timeperframe.numerator!=1||parms.parm.output.timeperframe.denominator!=30){failure("S_PARM");goto done;}
 if(ctl(V4L2_CID_MPEG_VIDEO_GOP_SIZE,30)||ctl(V4L2_CID_MPEG_VIDEO_B_FRAMES,0)||ctl(V4L2_CID_MPEG_VIDEO_FRAME_RC_ENABLE,1)||ctl(V4L2_CID_MPEG_VIDEO_BITRATE_MODE,V4L2_MPEG_VIDEO_BITRATE_MODE_CBR)||ctl(V4L2_CID_MPEG_VIDEO_FRAME_SKIP_MODE,V4L2_MPEG_VIDEO_FRAME_SKIP_MODE_DISABLED)||ctl(V4L2_CID_MPEG_VIDEO_HEADER_MODE,V4L2_MPEG_VIDEO_HEADER_MODE_JOINED_WITH_1ST_FRAME)||ctl(V4L2_CID_MPEG_VIDEO_BITRATE,w==640?2000000:4000000)){failure("common controls");goto done;}
 if((!hevc&&(ctl(V4L2_CID_MPEG_VIDEO_H264_PROFILE,V4L2_MPEG_VIDEO_H264_PROFILE_CONSTRAINED_BASELINE)||ctl(V4L2_CID_MPEG_VIDEO_H264_LEVEL,V4L2_MPEG_VIDEO_H264_LEVEL_3_1)||ctl(V4L2_CID_MPEG_VIDEO_H264_ENTROPY_MODE,V4L2_MPEG_VIDEO_H264_ENTROPY_MODE_CAVLC)))||(hevc&&(ctl(V4L2_CID_MPEG_VIDEO_HEVC_PROFILE,V4L2_MPEG_VIDEO_HEVC_PROFILE_MAIN)||ctl(V4L2_CID_MPEG_VIDEO_HEVC_LEVEL,V4L2_MPEG_VIDEO_HEVC_LEVEL_3_1)))){failure("codec controls");goto done;}
 if(map_pool(&in,INPUT)||map_pool(&out,OUTPUT)){failure("REQBUFS/MMAP");goto done;}
 memset(&fi,0,sizeof(fi));fi.type=INPUT;if(ioctl_e(VIDIOC_G_FMT,&fi)<0){failure("G_FMT");goto done;}
 rawsize=fi.fmt.pix_mp.plane_fmt[0].sizeimage;stride=fi.fmt.pix_mp.plane_fmt[0].bytesperline;
 if(stride!=alignu(w,128)||rawsize<stride*(alignu(h,32)+alignu(h/2,16))||rawsize>8*1024*1024){failure("input layout");goto done;}
 for(unsigned i=0;i<in.n;i++)if(in.m[i].n<rawsize){failure("input mmap size");goto done;}
 printf("LAYOUT stride=%u scan=%u size=%u input=%u output=%u\n",stride,alignu(h,32),rawsize,in.n,out.n);
 int ofd=open(argv[5],O_WRONLY|O_CREAT|O_EXCL|O_CLOEXEC,0600);if(ofd<0){failure("unique output file");goto done;}bitstream=fdopen(ofd,"wb");if(!bitstream){close(ofd);failure("fdopen");goto done;}
 for(unsigned i=0;i<out.n;i++)if(queue(&out,i,0,0,0)){failure("initial OUTPUT QBUF");goto done;}
 if(stream_on(&out)||stream_on(&in)){failure("STREAMON");goto done;}
 for(unsigned i=0;i<in.n&&submitted<FRAMES;i++){
  pattern(&in.m[i],w,h,stride,submitted);if(queue(&in,i,rawsize,pts(submitted),0)){failure("initial INPUT QBUF");goto done;}submitted++;
 }
 deadline=ms()+60000;
 while(ms()<deadline && !(eos&&returned==FRAMES+1)){
  struct v4l2_buffer b;struct v4l2_plane pl;int r=0;
  while((r=dequeue(&in,&b,&pl))>0){
   returned++;if(in.m[b.index].eos)eos_returned++;
   if(submitted<FRAMES){pattern(&in.m[b.index],w,h,stride,submitted);if(queue(&in,b.index,rawsize,pts(submitted),0)){failure("INPUT QBUF");goto done;}submitted++;}
   else if(submitted==FRAMES){if(queue(&in,b.index,0,pts(FRAMES),1)){failure("mapped EOS QBUF");goto done;}submitted++;}
  }
  if(r<0){failure("INPUT DQBUF");goto done;}
  while(!eos&&(r=dequeue(&out,&b,&pl))>0){
   unsigned n=pl.bytesused-pl.data_offset;uint64_t t=(uint64_t)b.timestamp.tv_sec*1000000+b.timestamp.tv_usec;
   if(n){unsigned char*p=out.m[b.index].p+pl.data_offset;int is_vcl=nals(p,n,hevc,&sets);if(is_vcl<0||fwrite(p,1,n,bitstream)!=n){failure("AnnexB/write");goto done;}
    if(is_vcl){unsigned j;for(j=0;j<FRAMES;j++)if(pts(j)==t)break;if(j==FRAMES||(seen&(1u<<j))||j!=coded){failure("PTS/order");goto done;}seen|=1u<<j;coded++;printf("FRAME index=%u pts_us=%llu bytes=%u flags=%x\n",j,(unsigned long long)t,n,b.flags);}
    else printf("HEADER bytes=%u flags=%x\n",n,b.flags);
   }
   if(b.flags&V4L2_BUF_FLAG_LAST){eos=1;printf("EOS payload=%u\n",n);}
   else if(queue(&out,b.index,0,0,0)){failure("OUTPUT QBUF");goto done;}
  }
  if(r<0){failure("OUTPUT DQBUF");goto done;}
  fflush(stdout);
  if(!(eos&&returned==FRAMES+1)){struct pollfd p={.fd=fd,.events=POLLIN|POLLOUT|POLLERR};int k=poll(&p,1,200);if(k<0&&errno!=EINTR){failure("poll");goto done;}if(k>0&&p.revents&POLLERR){failure("poll error");goto done;}}
 }
 if(!eos||eos_returned!=1||returned!=FRAMES+1||coded!=FRAMES||seen!=((1u<<FRAMES)-1)||sets!=(hevc?7u:6u)){failure("frame/EOS/header counts");goto done;}
done:
 if(fd>=0){int rc1=cleanup(&out),rc2=cleanup(&in);if(rc1||rc2)bad=1;if(close(fd)<0)failure("close");}
 if(bitstream&&fclose(bitstream))failure("bitstream fclose");
 printf("NATIVE_RESULT %s coded=%u input_returned=%u eos=%u eos_returned=%u sets=%u cleanup=%s\n",bad?"FAIL":"PASS",coded,returned,eos,eos_returned,sets,bad?"NOT_PROVEN":"ioctl_ok");
 /* Host must still verify actual bitstream/pixels and independent kernel END. */
 return bad?1:0;
}
