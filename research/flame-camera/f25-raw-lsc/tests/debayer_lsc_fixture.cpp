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

static unsigned lscDone;
static flame_lsc::Applied receipt;
static SwIspStats pairedStats[2]{};
static void lscCb(const flame_lsc::Applied &a) {++lscDone;receipt=a;}
static void run(bool rawOnly, bool previewOnly, unsigned invalid, bool rggb=false) {
 const unsigned stride=RAW_STRIDE+32,rawStride=W*2,rawBytes=rawStride*H;
 Buffer sensor(stride*H),corrected(stride*H),raw(rawBytes+64),nv(4024*3024*3/2+64),ref(4024*3024*3/2+64);
 memset(raw.data,0xca,raw.bytes);memset(nv.data,0xcb,nv.bytes);memset(ref.data,0xcb,ref.bytes);
 packRaw10(sensor,W,H,stride,rggb?3:0);
 std::vector<uint8_t> original(sensor.data,sensor.data+sensor.bytes);
 FrameBuffer in({{.fd=sensor.fd,.offset=0,.length=stride*H}});frameMeta(in,FrameMetadata::FrameSuccess,stride*H);
 auto st=std::make_unique<SwStatsCpu>();st->statsReady.connect(statCb);
 DebayerCpu d(std::move(st));
 StreamConfiguration ic,pc,rc;ic.pixelFormat=rggb?formats::SRGGB10_CSI2P:formats::SBGGR10_CSI2P;ic.size={W,H};ic.stride=stride;ic.frameSize=stride*H;
 pc.pixelFormat=formats::NV12;pc.size={4024,3024};rc.pixelFormat=rggb?formats::SRGGB16:formats::SBGGR16;rc.size={W,H};
 std::tie(pc.stride,pc.frameSize)=d.strideAndFrameSize(pc.pixelFormat,pc.size);
 std::tie(rc.stride,rc.frameSize)=d.strideAndFrameSize(rc.pixelFormat,rc.size);
 std::vector<std::reference_wrapper<StreamConfiguration>> c;
 if(!rawOnly)c.push_back(pc);
 if(!previewOnly)c.push_back(rc);
 assert(d.configure(ic,c,false)==0);
 unsigned yLen=pc.stride*pc.size.height,uvLen=yLen/2;
 FrameBuffer out({{.fd=nv.fd,.offset=0,.length=yLen},{.fd=nv.fd,.offset=yLen,.length=uvLen}});
 FrameBuffer rawOut({{.fd=raw.fd,.offset=0,.length=rawBytes}});
 d.inputBufferReady.connect(inCb);d.outputBufferReady.connect(outCb);d.lscApplied.connect(lscCb);
 flame_lsc::FrameParams p; p.enabled=true;p.cfa=rggb?flame_lsc::Cfa::Rggb:flame_lsc::Cfa::Bggr;p.requestFrame=11;p.captureSequence=11;
 p.sensorWidth=W;p.sensorHeight=H;p.meshWidth=17;p.meshHeight=13;p.black={52,48,49,53};
 p.mesh.resize(17*13*4);
 for(size_t i=0;i<p.mesh.size();++i)p.mesh[i]=1.f+float((i*19+3)%43)/32.f;
 auto canonical=p;
 if(invalid==1)p.captureSequence++;
 if(invalid==2)p.cfa=rggb?flame_lsc::Cfa::Bggr:flame_lsc::Cfa::Rggb;
 if(invalid==3)p.enabled=false;
 if(invalid==4)p.requestFrame++;
 inputDone=outputDone=statsDone=startCount=endCount=activeSync=lscDone=0;receipt={};failStart=false;failEnd=invalid==5;
 if(previewOnly)d.processCalibrated(11,&in,&out,paramsIdentity(),p);
 else d.processWithRawCalibrated(11,&in,rawOnly?nullptr:&out,&rawOut,paramsIdentity(),p);
 failEnd=false;
 assert(inputDone==1&&outputDone==(rawOnly||previewOnly?1:2)&&activeSync==0);
 assert(memcmp(sensor.data,original.data(),sensor.bytes)==0);
 if(invalid){
    assert(lscDone==0&&statsDone==0);
    if(rawOnly)assert(rawOut.metadata().status!=FrameMetadata::FrameSuccess);
    else assert(out.metadata().status!=FrameMetadata::FrameSuccess);
    printf("LSC reject rawOnly=%d previewOnly=%d case=%u PASS\n",rawOnly,previewOnly,invalid);return;
 }
 assert(lscDone==1&&statsDone==1&&receipt.processed==!rawOnly&&receipt.requestFrame==11&&receipt.captureSequence==11);
 SwIspStats stats{};assert(pread(d.getStatsFD().get(),&stats,sizeof(stats),0)==sizeof(stats));
 if(!rawOnly&&!previewOnly)pairedStats[rggb]=stats;
 else {
    auto &expected=pairedStats[rggb];
    assert(stats.sumR_==expected.sumR_&&stats.sumG_==expected.sumG_&&stats.sumB_==expected.sumB_&&stats.yHistogram==expected.yHistogram);
 }
 assert(receipt.meshWidth==17&&receipt.meshHeight==13&&receipt.mesh.size()==canonical.mesh.size());
 for(size_t i=0;i<receipt.mesh.size();++i)assert(receipt.mesh[i]==canonical.mesh[i]); // fixture nodes exact Q16
 if(!previewOnly){
  assert(rawOut.metadata().status==FrameMetadata::FrameSuccess&&rawOut.metadata().sequence==11&&rawOut.metadata().timestamp==1234567&&rawOut.metadata().planes()[0].bytesused==rawBytes);
  for(unsigned y=0;y<H;y++)for(unsigned x=0;x<W;x++){const auto*p0=sensor.data+y*stride+x/4*5;unsigned expected=(p0[x%4]<<2)|((p0[4]>>(2*(x%4)))&3);const auto*q=raw.data+y*rawStride+x*2;assert((unsigned(q[0])|(unsigned(q[1])<<8))==expected);}
  for(size_t i=rawBytes;i<raw.bytes;i++)assert(raw.data[i]==0xca);
 }
 if(!rawOnly){
   assert(out.metadata().status==FrameMetadata::FrameSuccess&&out.metadata().timestamp==1234567);
   // Independent pure correction stage then the unchanged standard Debayer
   // path must produce byte-identical output to the integrated LSC worker.
   flame_lsc::Plan plan;assert(plan.prepare(canonical));
   assert(plan.apply(sensor.data,sensor.bytes,stride,corrected.data,corrected.bytes,stride));
   FrameBuffer corr({{.fd=corrected.fd,.offset=0,.length=stride*H}});frameMeta(corr,FrameMetadata::FrameSuccess,stride*H);
   auto rs=std::make_unique<SwStatsCpu>();DebayerCpu only(std::move(rs));assert(!only.configure(ic,{pc},false));
   FrameBuffer refFb({{.fd=ref.fd,.offset=0,.length=yLen},{.fd=ref.fd,.offset=yLen,.length=uvLen}});
   only.process(11,&corr,&refFb,paramsIdentity());assert(refFb.metadata().status==FrameMetadata::FrameSuccess);
   assert(!memcmp(nv.data,ref.data,yLen+uvLen));
   // Nontrivial correction must also change actual NV12 from uncorrected.
   only.process(11,&in,&refFb,paramsIdentity());assert(memcmp(nv.data,ref.data,yLen+uvLen));
 }
 assert(!activeSync);
 printf("actual Debayer LSC %s rawOnly=%d previewOnly=%d: raw/source exact, %s, identical corrected stats, matched proof/seq PASS\n",rggb?"RGGB":"BGGR",rawOnly,previewOnly,rawOnly?"RAW-only no processed output":"NV12 equals separately corrected input");
}
int main(){run(false,false,0);run(true,false,0);run(false,true,0);run(false,false,1);run(false,false,2);run(true,false,3);run(false,true,4);run(false,false,5);run(false,false,0,true);run(true,false,0,true);run(false,true,0,true);}
