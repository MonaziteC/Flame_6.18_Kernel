// SPDX-License-Identifier: LGPL-2.1-or-later
// Offline integration test of actual libcamera CPU Debayer and NV12 conversion.
// Generates synthetic RAW10 frames, never accesses a camera or stores real imagery.
#include <algorithm>
#include <cassert>
#include <chrono>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <memory>
#include <sys/mman.h>
#include <linux/videodev2.h>
#include <linux/dma-buf.h>
#include <stdarg.h>
#include <errno.h>
#include <unistd.h>
#include <vector>

#include <libcamera/formats.h>
#include <libcamera/framebuffer.h>
#include <libcamera/stream.h>
#include "libcamera/internal/framebuffer.h"
#include "libcamera/internal/v4l2_pixelformat.h"
#include "debayer_cpu.h"

using namespace libcamera;

// memfd is cached host memory, not a DMA-BUF. The only mocked layer
// is the DMA-sync ioctl boundary; all debayer, mapping, conversion and
// callback metadata code under test comes from the actual libcamera sources.
static bool failStart,failEnd;
static unsigned startCount,endCount,activeSync;
extern "C" int __wrap_ioctl(int fd,unsigned long req,...) {
 va_list ap;va_start(ap,req);void *arg=va_arg(ap,void*);va_end(ap);
 assert(fd>=0 && req==DMA_BUF_IOCTL_SYNC);
 auto *sync=static_cast<dma_buf_sync*>(arg);
 if(sync->flags&DMA_BUF_SYNC_END) {
  assert(activeSync>0);activeSync--;endCount++;
  if(failEnd){errno=EIO;return -1;}
 } else {
  startCount++;
  if(failStart){errno=EIO;return -1;}
  activeSync++;
 }
 return 0;
}
static constexpr unsigned W=4032,H=3024,RAW_STRIDE=5040;
static constexpr unsigned RAW_BYTES=15240960;

struct Buffer {
 SharedFD fd;
 uint8_t *data;
 size_t bytes;
 Buffer(size_t n):fd(UniqueFD(memfd_create("flame-synthetic-camera-test",MFD_CLOEXEC))),data(nullptr),bytes(n) {
  assert(fd.isValid());assert(ftruncate(fd.get(),n)==0);
  data=static_cast<uint8_t*>(mmap(nullptr,n,PROT_READ|PROT_WRITE,MAP_SHARED,fd.get(),0));
  assert(data!=MAP_FAILED);
 }
 ~Buffer(){munmap(data,bytes);}
};

static void packRaw10(Buffer &b,unsigned w,unsigned h,unsigned stride,unsigned order) {
 // Pixel values are 10-bit true synthetic RGB/mosaic. Deliberately nonzero low bits.
 const unsigned values[]={220*4+3,120*4+1,28*4+2}; // R,G,B
 // BGGR / GBRG / GRBG / RGGB as physically reported after mirror rotation.
 const unsigned cfa[4][4]={{2,1,1,0},{1,2,0,1},{1,0,2,1},{0,1,1,2}};
 memset(b.data,0xa5,b.bytes);
 for(unsigned y=0;y<h;y++){
  uint8_t *row=b.data+(size_t)y*stride;
  for(unsigned x=0;x<w;x+=4) {
   unsigned lo=0;
   for(unsigned k=0;k<4;k++){
    unsigned v=values[cfa[order][(y%2)*2+(x+k)%2]];
    row[k]=v>>2;lo|=(v&3)<<(2*k);
   }
   row[4]=lo;row+=5;
  }
 }
}
static uint8_t full_y(unsigned r,unsigned g,unsigned b){return (77*r+150*g+29*b+128)/256;}
static uint8_t full_u(unsigned r,unsigned g,unsigned b){return (-43*(int)r-85*(int)g+128*(int)b+128*256+128)/256;}
static uint8_t full_v(unsigned r,unsigned g,unsigned b){return (128*(int)r-107*(int)g-21*(int)b+128*256+128)/256;}
static DebayerParams paramsIdentity() {
 DebayerParams p={};
 for(unsigned i=0;i<256;i++){p.red[i]=p.green[i]=p.blue[i]=p.gammaLut[i]=i;}
 return p;
}
static void frameMeta(FrameBuffer &b,FrameMetadata::Status status,unsigned bytes) {
 auto &m=b._d()->metadata();m.status=status;m.sequence=11;m.timestamp=1234567;m.planes()[0].bytesused=bytes;
}
static void run(unsigned ow,unsigned oh,PixelFormat pf,unsigned order,bool shared,bool aligned,
                FrameMetadata::Status inputStatus=FrameMetadata::FrameSuccess,bool shortPayload=false,bool shortOut=false,bool startFail=false,bool endFail=false) {
 unsigned stride=RAW_STRIDE+(aligned?32:0);
 const unsigned bytes=stride*H;
 assert(RAW_STRIDE*H==RAW_BYTES);
 Buffer raw(bytes);packRaw10(raw,W,H,stride,order);
 FrameBuffer in({{.fd=raw.fd,.offset=0,.length=bytes}});
 frameMeta(in,inputStatus,shortPayload?bytes-1:bytes);
 auto stats=std::make_unique<SwStatsCpu>();assert(stats->isValid());DebayerCpu d(std::move(stats));
 StreamConfiguration ic;ic.pixelFormat=pf;ic.size={W,H};ic.stride=stride;ic.frameSize=bytes;
 StreamConfiguration oc;oc.pixelFormat=formats::NV12;oc.size={ow,oh};
 std::tie(oc.stride,oc.frameSize)=d.strideAndFrameSize(oc.pixelFormat,oc.size);
 assert(oc.stride&&oc.frameSize);assert(!d.configure(ic,{std::ref(oc)},false));
 const auto sizes=d.planeSizes();
 assert(sizes.size()==2&&sizes[0]==oc.stride*oh&&sizes[1]==sizes[0]/2&&oc.frameSize==sizes[0]+sizes[1]);
 Buffer y(sizes[0]+(shared?sizes[1]:0)+4096),uv(sizes[1]+4096);
 memset(y.data,0x5a,y.bytes);memset(uv.data,0x5a,uv.bytes);
 // Intentional capacity short by one, despite adequate backing fd.
 FrameBuffer out({{.fd=y.fd,.offset=0,.length=sizes[0]},
  {.fd=shared?y.fd:uv.fd,.offset=shared?sizes[0]:0,.length=sizes[1]-(shortOut?1:0)}});
 uint8_t *uvData=shared?y.data+sizes[0]:uv.data;
 failStart=startFail;failEnd=endFail;startCount=endCount=activeSync=0;
 const auto t=std::chrono::steady_clock::now();
 d.process(11,&in,&out,paramsIdentity());
 const auto us=std::chrono::duration_cast<std::chrono::microseconds>(std::chrono::steady_clock::now()-t).count();
 const auto &m=out.metadata();
 assert(!activeSync);
 if(shortOut||shortPayload||inputStatus!=FrameMetadata::FrameSuccess||startFail||endFail) {
  bool safe=m.status!=FrameMetadata::FrameSuccess&&m.planes()[0].bytesused==0&&m.planes()[1].bytesused==0;
  if(!endFail){
   for(size_t i=0;i<y.bytes;i++)safe=safe&&y.data[i]==0x5a;
   for(size_t i=0;i<uv.bytes;i++)safe=safe&&uv.data[i]==0x5a;
  }
  printf("negative inputstatus=%u shortPayload=%d shortOutput=%d startFail=%d endFail=%d status=%u bytesused=%u,%u %s\n",
      inputStatus,shortPayload,shortOut,startFail,endFail,m.status,m.planes()[0].bytesused,m.planes()[1].bytesused,safe?"PASS":"FAIL");
  assert(safe);return;
 }
 assert(startCount==(shared?2u:3u)&&startCount==endCount);
 assert(m.status==FrameMetadata::FrameSuccess&&m.sequence==11&&m.timestamp==1234567);
 assert(m.planes()[0].bytesused==sizes[0]&&m.planes()[1].bytesused==sizes[1]);
 const uint8_t vy=full_y(220,120,28),vu=full_u(220,120,28),vv=full_v(220,120,28);
 for(unsigned row=0;row<oh;row++)
  for(unsigned x=0;x<ow;x++)assert(y.data[(size_t)row*oc.stride+x]==vy);
 for(unsigned row=0;row<oh/2;row++)
  for(unsigned x=0;x<ow;x+=2){assert(uvData[(size_t)row*oc.stride+x]==vu);assert(uvData[(size_t)row*oc.stride+x+1]==vv);}
 // No writes into memory tail, including shared allocation after UV.
 for(size_t i=(shared?sizes[0]+sizes[1]:sizes[0]);i<y.bytes;i++)assert(y.data[i]==0x5a);
 if(!shared)for(size_t i=sizes[1];i<uv.bytes;i++)assert(uv.data[i]==0x5a);
 printf("PASS order=%u %ux%u->%ux%u stride=%u input=%u NV12=%u+%u yuv=%u,%u,%u shared=%d us=%lld\n",
    order,W,H,ow,oh,stride,bytes,sizes[0],sizes[1],vy,vu,vv,shared,(long long)us);fflush(stdout);
}
static void badConfig() {
 auto stats=std::make_unique<SwStatsCpu>();DebayerCpu d(std::move(stats));
 StreamConfiguration ic,oc;ic.pixelFormat=formats::SBGGR10_CSI2P;ic.size={W,H};
 oc.pixelFormat=formats::NV12;oc.size={640,480};std::tie(oc.stride,oc.frameSize)=d.strideAndFrameSize(oc.pixelFormat,oc.size);
 ic.stride=RAW_STRIDE-1;ic.frameSize=ic.stride*H;assert(d.configure(ic,{std::ref(oc)},false)==-EINVAL);
 ic.stride=RAW_STRIDE;ic.frameSize=0;assert(d.configure(ic,{std::ref(oc)},false)==-EINVAL);
 puts("PASS zero sizeimage previously forwarded is rejected");
 ic.stride=RAW_STRIDE;ic.frameSize=RAW_BYTES-1;assert(d.configure(ic,{std::ref(oc)},false)==-EINVAL);
 ic.frameSize=RAW_BYTES;ic.size.width=W-1;assert(d.configure(ic,{std::ref(oc)},false)==-EINVAL);
 puts("PASS invalid stride, input frame size, partial RAW10 group rejected");
}
int main(int argc,char **argv){
 assert(V4L2PixelFormat(V4L2_PIX_FMT_SBGGR10P).toPixelFormat()==formats::SBGGR10_CSI2P);
 if(argc>1&&strcmp(argv[1],"negative")==0){
  run(640,480,formats::SBGGR10_CSI2P,0,true,false,FrameMetadata::FrameSuccess,false,true);
  run(640,480,formats::SBGGR10_CSI2P,0,true,false,FrameMetadata::FrameSuccess,true,false);
  run(640,480,formats::SBGGR10_CSI2P,0,true,false,FrameMetadata::FrameCancelled,false,false);
  run(640,480,formats::SBGGR10_CSI2P,0,true,false,FrameMetadata::FrameError,false,false);
  run(640,480,formats::SBGGR10_CSI2P,0,true,false,FrameMetadata::FrameSuccess,false,false,true,false);
  run(640,480,formats::SBGGR10_CSI2P,0,true,false,FrameMetadata::FrameSuccess,false,false,false,true);
  badConfig();
  return 0;
 }
 run(4024,3024,formats::SBGGR10_CSI2P,0,true,false);
 run(1920,1080,formats::SBGGR10_CSI2P,0,false,false);
 run(640,480,formats::SBGGR10_CSI2P,0,true,true);
 run(640,480,formats::SGBRG10_CSI2P,1,false,false);
 run(640,480,formats::SGRBG10_CSI2P,2,true,false);
 run(640,480,formats::SRGGB10_CSI2P,3,false,false);
 return 0;
}
