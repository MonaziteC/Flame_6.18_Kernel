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
    unsigned ch=cfa[order][(y%2)*2+(x+k)%2];
    unsigned z=(x+k)*0x9e3779b9u ^ y*0x85ebca6bu ^ unsigned(ch*0x27d4eb2fu);
    z ^= z >> 16; z*=0x7feb352du; z ^= z >> 15;
    unsigned v=((z ^ values[ch]) & 1023u);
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
 for(unsigned i=0;i<256;i++){p.red[i]=(i*9+4)/10;p.green[i]=i;p.blue[i]=i/2;p.gammaLut[i]=(i*i+255)/256;
    p.redCcm[i]={short(i),short(i/7),0};p.greenCcm[i]={0,short(i),short(i/9)};p.blueCcm[i]={short(-int(i)/7),0,short(i)};}
 return p;
}
static void frameMeta(FrameBuffer &b,FrameMetadata::Status status,unsigned bytes) {
 auto &m=b._d()->metadata();m.status=status;m.sequence=11;m.timestamp=1234567;m.planes()[0].bytesused=bytes;
}

static unsigned inputDone,outputDone,statsDone;
static void inCb(FrameBuffer*){inputDone++;}
static void outCb(FrameBuffer*){outputDone++;}
static void statCb(uint32_t,uint32_t){statsDone++;}
static void run(bool previewOnly,bool rawOnly,bool shortRaw,bool shortInput,bool wrongCfa,bool endFail){
 const unsigned stride=RAW_STRIDE+32,rawStride=W*2,rawBytes=rawStride*H;
 Buffer sensor(stride*H),raw(rawBytes+64),nv(4024*3024*3/2+64),ref(4024*3024*3/2+64);
 memset(raw.data,0xca,raw.bytes);memset(nv.data,0xcb,nv.bytes);memset(ref.data,0xcb,ref.bytes);
 packRaw10(sensor,W,H,stride,0);
 FrameBuffer in({{.fd=sensor.fd,.offset=0,.length=stride*H}});frameMeta(in,FrameMetadata::FrameSuccess,stride*H-(shortInput?1:0));
 auto st=std::make_unique<SwStatsCpu>();st->statsReady.connect(statCb);
 DebayerCpu d(std::move(st));
 StreamConfiguration ic,pc,rc;ic.pixelFormat=formats::SBGGR10_CSI2P;ic.size={W,H};ic.stride=stride;ic.frameSize=stride*H;
 pc.pixelFormat=formats::NV12;pc.size={4024,3024};
 rc.pixelFormat=wrongCfa?formats::SRGGB16:formats::SBGGR16;rc.size={W,H};
 std::tie(pc.stride,pc.frameSize)=d.strideAndFrameSize(pc.pixelFormat,pc.size);
 std::tie(rc.stride,rc.frameSize)=d.strideAndFrameSize(rc.pixelFormat,rc.size);
 assert(rc.stride==rawStride&&rc.frameSize==rawBytes);
 std::vector<std::reference_wrapper<StreamConfiguration>> c;
 if(!rawOnly)c.push_back(pc);if(!previewOnly)c.push_back(rc);
 int conf=d.configure(ic,c,false);
 if(wrongCfa){assert(conf<0);return;}assert(conf==0);
 unsigned yLen=pc.stride*pc.size.height,uvLen=yLen/2;
 FrameBuffer out({{.fd=nv.fd,.offset=0,.length=yLen},{.fd=nv.fd,.offset=yLen,.length=uvLen}});
 FrameBuffer rawOut({{.fd=raw.fd,.offset=0,.length=rawBytes-(shortRaw?1:0)}});
 d.inputBufferReady.connect(inCb);d.outputBufferReady.connect(outCb);
 inputDone=outputDone=statsDone=startCount=endCount=activeSync=0;failStart=false;failEnd=endFail;
 if(previewOnly)d.process(11,&in,&out,paramsIdentity());
 else d.processWithRaw(11,&in,rawOnly?nullptr:&out,&rawOut,paramsIdentity());
 assert(inputDone==1&&outputDone==(rawOnly||previewOnly?1:2)&&activeSync==0);
 if(shortRaw||shortInput||endFail){
    assert(rawOut.metadata().status!=FrameMetadata::FrameSuccess&&rawOut.metadata().planes()[0].bytesused==0);
    if(!rawOnly)assert(out.metadata().status!=FrameMetadata::FrameSuccess&&out.metadata().planes()[0].bytesused==0);
    printf("negative dual shortRaw=%d shortInput=%d endFail=%d PASS\n",shortRaw,shortInput,endFail);return;
 }
 assert(statsDone==1);
 if(!previewOnly){
  assert(rawOut.metadata().status==FrameMetadata::FrameSuccess&&rawOut.metadata().sequence==11&&rawOut.metadata().timestamp==1234567&&rawOut.metadata().planes()[0].bytesused==rawBytes);
  for(unsigned y=0;y<H;y++)for(unsigned x=0;x<W;x++){const auto*p=sensor.data+y*stride+x/4*5;unsigned expected=(p[x%4]<<2)|((p[4]>>(2*(x%4)))&3);const auto*q=raw.data+y*rawStride+x*2;assert((unsigned(q[0])|(unsigned(q[1])<<8))==expected);}
  for(size_t i=rawBytes;i<raw.bytes;i++)assert(raw.data[i]==0xca);
 }
 if(!rawOnly){
   assert(out.metadata().status==FrameMetadata::FrameSuccess&&out.metadata().timestamp==1234567);
   auto rs=std::make_unique<SwStatsCpu>();DebayerCpu only(std::move(rs));assert(!only.configure(ic,{pc},false));
   FrameBuffer refFb({{.fd=ref.fd,.offset=0,.length=yLen},{.fd=ref.fd,.offset=yLen,.length=uvLen}});
   only.process(11,&in,&refFb,paramsIdentity());assert(refFb.metadata().status==FrameMetadata::FrameSuccess);
   assert(!memcmp(nv.data,ref.data,yLen+uvLen));
 }
 assert(!activeSync);
 printf("actual DebayerCpu previewOnly=%d rawOnly=%d identical NV12; same seq/timestamp one input/two outputs one stats PASS\n",previewOnly,rawOnly);
}
int main(){run(false,false,false,false,false,false);run(false,true,false,false,false,false);run(true,false,false,false,false,false);run(false,false,true,false,false,false);run(false,false,false,true,false,false);run(false,false,false,false,true,false);run(false,false,false,false,false,true);}
