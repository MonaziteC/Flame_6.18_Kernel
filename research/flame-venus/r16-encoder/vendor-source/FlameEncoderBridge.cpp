/* SPDX-License-Identifier: BSD-3-Clause
 * Candidate C2 -> guarded native Venus, never imports Android dma-buf into Venus.
 */
#include "FlameEncoderBridge.h"
#include <C2AllocatorGralloc.h>
#include <ui/GraphicBuffer.h>
#include <ui/GraphicBufferMapper.h>
#include <utils/Errors.h>
#include <algorithm>
#include <array>
#include <limits>
#include <cerrno>
#include <cstring>
#include <cstdlib>
#include <fcntl.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <sys/sysmacros.h>
#include <unistd.h>
namespace android::flame_encoder {
namespace {
constexpr uint32_t IN=V4L2_BUF_TYPE_VIDEO_OUTPUT_MPLANE,OUT=V4L2_BUF_TYPE_VIDEO_CAPTURE_MPLANE;
constexpr size_t kMaxPlane=8*1024*1024,kMaxHeaders=64*1024;
constexpr uint32_t align(uint32_t n,uint32_t a){return (n+a-1)&~(a-1);}
constexpr uint32_t code(char a,char b,char c,char d){return uint32_t(a)|(uint32_t(b)<<8)|(uint32_t(c)<<16)|(uint32_t(d)<<24);}
bool validNode(const std::string& node) {
 const std::string prefix="/dev/video";
 return node.rfind(prefix,0)==0&&node.size()>prefix.size()&&node.size()<=prefix.size()+3&&
  std::all_of(node.begin()+prefix.size(),node.end(),[](char c){return c>='0'&&c<='9';});
}
bool capString(const unsigned char* s,size_t n,const char* expected){
 const void* end=std::memchr(s,0,n);
 return end&&size_t(static_cast<const unsigned char*>(end)-s)==std::strlen(expected)&&!std::memcmp(s,expected,std::strlen(expected));
}
bool annexB(const uint8_t* p,size_t n,bool hevc,bool& vcl,bool& headers){
 vcl=false;headers=false;bool found=false;
 for(size_t i=0;i+3<n;){
  if(p[i]||p[i+1]||(p[i+2]!=1&&(p[i+2]||i+4>=n||p[i+3]!=1))){i++;continue;}
  size_t j=i+(p[i+2]==1?3:4);if(j>=n)return false;
  unsigned t=hevc?(p[j]>>1)&63:p[j]&31;found=true;
  if(hevc){vcl|=t<=31;headers|=t>=32&&t<=34;}
  else{vcl|=t>=1&&t<=5;headers|=t==7||t==8;}
  i=j+1;
 }
 return found;
}
}
bool isQualificationGeometry(const Geometry& g){
 return (g.fourcc==V4L2_PIX_FMT_H264||g.fourcc==V4L2_PIX_FMT_HEVC)&&g.fps==30&&
        ((g.width==640&&g.height==480&&g.bitrate==2000000)||
         (g.width==1280&&g.height==720&&g.bitrate==4000000));
}
bool copyGraphicToNv12(const C2ConstGraphicBlock& block,uint32_t w,uint32_t h,
                       uint32_t stride,uint32_t scan,uint8_t* dest,size_t length){
 if(!dest||!block.handle()||!w||!h||(w|h)&1||stride!=align(w,128)||scan!=align(h,32)||
    block.width()<w||block.height()<h)return false;
 const uint64_t uv=uint64_t(stride)*scan, need=uv+uint64_t(stride)*align(h/2,16);
 if(need>length||length>kMaxPlane)return false;
 // Mirror the proven decoder-side Mapper5 bounds validation in reverse.
 const C2Handle* handle=block.handle();
 uint32_t width=0,height=0,format=0,rowStride=0,generation=0,slot=0;
 uint64_t usage=0,id=0;
 _UnwrapNativeCodec2GrallocMetadata(handle,&width,&height,&format,&usage,&rowStride,&generation,&id,&slot);
 if(width<w||height<h||!rowStride)return false;
 native_handle_t* raw=UnwrapNativeCodec2GrallocHandle(handle);
 if(!raw)return false;
 if(raw->numFds<1){native_handle_delete(raw);return false;}
 sp<GraphicBuffer> graphic=new GraphicBuffer(raw,GraphicBuffer::CLONE_HANDLE,width,height,format,1,usage,rowStride);
 native_handle_delete(raw);
 if(graphic->initCheck()!=OK||!graphic->handle)return false;
 auto& mapper=GraphicBufferMapper::get();
 uint64_t mw=0,mh=0,mod=0,alloc=0;uint32_t fourcc=0;
 std::vector<ui::PlaneLayout> planes;
 if(mapper.getWidth(graphic->handle,&mw)!=OK||mapper.getHeight(graphic->handle,&mh)!=OK||mw!=width||mh!=height||
    mapper.getPixelFormatFourCC(graphic->handle,&fourcc)!=OK||mapper.getPixelFormatModifier(graphic->handle,&mod)!=OK||mod||
    mapper.getAllocationSize(graphic->handle,&alloc)!=OK||!alloc||alloc>std::numeric_limits<size_t>::max()||
    mapper.getPlaneLayouts(graphic->handle,&planes)!=OK||(planes.size()!=2&&planes.size()!=3))return false;
 if(fourcc!=code('N','V','1','2')&&fourcc!=code('N','V','2','1')&&fourcc!=code('Y','U','1','2')&&fourcc!=code('Y','V','1','2'))return false;
 auto acquired=block.map();if(acquired.wait(1000000000LL)!=C2_OK)return false;
 const C2GraphicView view=acquired.get();
 if(view.error()!=C2_OK||view.width()<w||view.height()<h)return false;
 const auto crop=view.crop();if(crop.left||crop.top||crop.width!=w||crop.height!=h)return false;
 const auto layout=view.layout();auto data=view.data();
 if(!data||layout.type!=C2PlanarLayout::TYPE_YUV||layout.numPlanes!=3||layout.rootPlanes!=planes.size())return false;
 constexpr char name[]="android.hardware.graphics.common.PlaneLayoutComponentType";
 constexpr std::array<int64_t,3> val{1,2,4};
 std::array<size_t,3> physical{}, componentOffset{}, extent{};
 constexpr std::array<C2PlaneInfo::channel_t,3> channels{C2PlaneInfo::CHANNEL_Y,C2PlaneInfo::CHANNEL_CB,C2PlaneInfo::CHANNEL_CR};
 for(size_t i=0;i<3;++i){
  const auto info=layout.planes[i];size_t ss=i?2:1;bool found=false;
  if(!data[i]||info.channel!=channels[i]||info.rowInc<=0||info.colInc<=0||info.rowSampling!=ss||info.colSampling!=ss||
     info.allocatedDepth!=8||info.bitDepth!=8||info.rightShift)return false;
  for(size_t pi=0;pi<planes.size();++pi){const auto& p=planes[pi];for(const auto& c:p.components){
   if(c.type.name!=name||c.type.value!=val[i])continue;
   if(found||p.offsetInBytes<0||p.totalSizeInBytes<=0||p.strideInBytes!=info.rowInc||
      p.sampleIncrementInBits!=int64_t(info.colInc)*8||p.horizontalSubsampling!=int64_t(ss)||p.verticalSubsampling!=int64_t(ss)||
      p.widthInSamples<int64_t(w/ss)||p.heightInSamples<int64_t(h/ss)||c.sizeInBits!=8||c.offsetInBits<0||
      c.offsetInBits%8||c.offsetInBits>=p.sampleIncrementInBits||
      uint64_t(p.offsetInBytes)>alloc||uint64_t(p.totalSizeInBytes)>alloc-uint64_t(p.offsetInBytes))return false;
   uint64_t component=uint64_t(c.offsetInBits/8);
   uint64_t max=uint64_t(h/ss-1)*uint64_t(info.rowInc)+uint64_t(w/ss-1)*uint64_t(info.colInc);
   if(component>=uint64_t(p.totalSizeInBytes)||max>=uint64_t(p.totalSizeInBytes)-component)return false;
   physical[i]=pi;componentOffset[i]=component;extent[i]=max+1;found=true;
  }}
  if(!found)return false;
 }
 // Match exact DRM format and C2 component roots, not merely safe byte extents.
 const bool nv12=fourcc==code('N','V','1','2'),nv21=fourcc==code('N','V','2','1');
 const bool semiplanar=nv12||nv21;
 if(layout.planes[0].colInc!=1||layout.planes[0].rootIx!=0||layout.planes[0].offset||componentOffset[0]||
    physical[0]==physical[1]||physical[0]==physical[2])return false;
 if(semiplanar){
  const size_t root=nv12?1:2,other=nv12?2:1;
  if(planes.size()!=2||physical[1]!=physical[2]||
     layout.planes[root].rootIx!=root||layout.planes[root].offset||
     layout.planes[other].rootIx!=root||layout.planes[other].offset!=1||
     componentOffset[root]!=0||componentOffset[other]!=1||
     layout.planes[1].colInc!=2||layout.planes[2].colInc!=2||
     layout.planes[1].rowInc!=layout.planes[2].rowInc)return false;
 }else{
  if(planes.size()!=3||physical[1]==physical[2])return false;
  for(size_t i=1;i<3;++i)if(layout.planes[i].colInc!=1||layout.planes[i].rootIx!=i||
      layout.planes[i].offset||componentOffset[i])return false;
 }
 for(size_t i=0;i<3;++i){
  const auto info=layout.planes[i];const size_t ri=info.rootIx;
  if(ri>=3||layout.planes[ri].rootIx!=ri||layout.planes[ri].offset||physical[i]!=physical[ri]||
     componentOffset[i]<componentOffset[ri]||info.offset!=componentOffset[i]-componentOffset[ri])return false;
  const uintptr_t root=reinterpret_cast<uintptr_t>(data[ri]);
  if(root>UINTPTR_MAX-info.offset||reinterpret_cast<uintptr_t>(data[i])!=root+info.offset)return false;
 }
 for(size_t i=0;i<3;++i)for(size_t j=i+1;j<3;++j){
  const uintptr_t a=reinterpret_cast<uintptr_t>(data[i]), b=reinterpret_cast<uintptr_t>(data[j]);
  if(a<componentOffset[i]||b<componentOffset[j]||extent[i]>UINTPTR_MAX-a||extent[j]>UINTPTR_MAX-b)return false;
  if(physical[i]==physical[j]){if(a-componentOffset[i]!=b-componentOffset[j])return false;}
  else if(!(a+extent[i]<=b||b+extent[j]<=a))return false;
 }
 std::memset(dest,0,length);std::memset(dest+uv,128,need-uv);
 for(uint32_t y=0;y<h;++y)for(uint32_t x=0;x<w;++x)
   dest[size_t(y)*stride+x]=data[0][size_t(y)*layout.planes[0].rowInc+size_t(x)*layout.planes[0].colInc];
 for(uint32_t y=0;y<h/2;++y)for(uint32_t x=0;x<w/2;++x){
   dest[uv+size_t(y)*stride+2*x]=data[1][size_t(y)*layout.planes[1].rowInc+size_t(x)*layout.planes[1].colInc];
   dest[uv+size_t(y)*stride+2*x+1]=data[2][size_t(y)*layout.planes[2].rowInc+size_t(x)*layout.planes[2].colInc];
 }
 return true;
}
Bridge::~Bridge(){(void)close();}
int Bridge::xio(unsigned long op,void* p){int r;do{r=ioctl(fd_,op,p);}while(r<0&&errno==EINTR);return r;}
bool Bridge::setControl(uint32_t id,int32_t value){v4l2_control c{};c.id=id;c.value=value;return !xio(VIDIOC_S_CTRL,&c)&&c.value==value;}
bool Bridge::configure(){
 for(auto type:{OUT,IN}){
   v4l2_format f{};f.type=type;f.fmt.pix_mp.width=g_.width;f.fmt.pix_mp.height=g_.height;f.fmt.pix_mp.field=V4L2_FIELD_NONE;
   const auto fmt=type==IN?V4L2_PIX_FMT_NV12:g_.fourcc;f.fmt.pix_mp.pixelformat=fmt;
   if(xio(VIDIOC_S_FMT,&f)||f.fmt.pix_mp.width!=g_.width||f.fmt.pix_mp.height!=g_.height||f.fmt.pix_mp.pixelformat!=fmt||f.fmt.pix_mp.num_planes!=1)return false;
 }
 v4l2_streamparm sp{};sp.type=IN;sp.parm.output.timeperframe.numerator=1;sp.parm.output.timeperframe.denominator=30;
 if(xio(VIDIOC_S_PARM,&sp)||sp.parm.output.timeperframe.numerator!=1||sp.parm.output.timeperframe.denominator!=30)return false;
 if(!setControl(V4L2_CID_MPEG_VIDEO_GOP_SIZE,30)||!setControl(V4L2_CID_MPEG_VIDEO_B_FRAMES,0)||
    !setControl(V4L2_CID_MPEG_VIDEO_FRAME_RC_ENABLE,1)||!setControl(V4L2_CID_MPEG_VIDEO_BITRATE_MODE,V4L2_MPEG_VIDEO_BITRATE_MODE_CBR)||
    !setControl(V4L2_CID_MPEG_VIDEO_FRAME_SKIP_MODE,V4L2_MPEG_VIDEO_FRAME_SKIP_MODE_DISABLED)||
    !setControl(V4L2_CID_MPEG_VIDEO_HEADER_MODE,V4L2_MPEG_VIDEO_HEADER_MODE_JOINED_WITH_1ST_FRAME)||
    !setControl(V4L2_CID_MPEG_VIDEO_BITRATE,g_.bitrate))return false;
 if(g_.fourcc==V4L2_PIX_FMT_H264) {
   if(!setControl(V4L2_CID_MPEG_VIDEO_H264_PROFILE,V4L2_MPEG_VIDEO_H264_PROFILE_CONSTRAINED_BASELINE)||
      !setControl(V4L2_CID_MPEG_VIDEO_H264_LEVEL,V4L2_MPEG_VIDEO_H264_LEVEL_3_1)||
      !setControl(V4L2_CID_MPEG_VIDEO_H264_ENTROPY_MODE,V4L2_MPEG_VIDEO_H264_ENTROPY_MODE_CAVLC))return false;
 } else if(!setControl(V4L2_CID_MPEG_VIDEO_HEVC_PROFILE,V4L2_MPEG_VIDEO_HEVC_PROFILE_MAIN)||
           !setControl(V4L2_CID_MPEG_VIDEO_HEVC_LEVEL,V4L2_MPEG_VIDEO_HEVC_LEVEL_3_1))return false;
 return true;
}
bool Bridge::allocate(Pool& p,uint32_t type){
 p.type=type;v4l2_requestbuffers req{};req.count=8;req.type=type;req.memory=V4L2_MEMORY_MMAP;
 if(xio(VIDIOC_REQBUFS,&req)||req.count<4||req.count>p.slots.size())return false;
 p.count=req.count;
 for(size_t i=0;i<p.count;++i){
  v4l2_plane pl{};v4l2_buffer b{};b.type=type;b.memory=V4L2_MEMORY_MMAP;b.index=i;b.length=1;b.m.planes=&pl;
  if(xio(VIDIOC_QUERYBUF,&b)||b.length!=1||!pl.length||pl.length>kMaxPlane)return false;
  void* q=mmap(nullptr,pl.length,PROT_READ|PROT_WRITE,MAP_SHARED,fd_,pl.m.mem_offset);
  if(q==MAP_FAILED)return false;
  p.slots[i].p=q;p.slots[i].length=pl.length;
 }
 return true;
}
bool Bridge::openExact(const std::string& node,const Geometry& g){
 // The owner of this bridge MUST already validate the immutable native and
 // late-public process evidence. No auto-discovery or legacy-QTI fallback.
 if(fd_>=0||fault_||!validNode(node)||!isQualificationGeometry(g))return false;
 g_=g;sentEos_=last_=eosReturned_=false;headers_.clear();
 fd_=::open(node.c_str(),O_RDWR|O_NONBLOCK|O_CLOEXEC|O_NOFOLLOW);
 if(fd_<0)return false;
 v4l2_capability caps{};struct stat st{};
 bool ok=!fstat(fd_,&st)&&S_ISCHR(st.st_mode)&&major(st.st_rdev)==81&&minor(st.st_rdev)==unsigned(std::strtoul(node.c_str()+10,nullptr,10))&&!xio(VIDIOC_QUERYCAP,&caps)&&capString(caps.driver,sizeof(caps.driver),"qcom-venus")&&capString(caps.card,sizeof(caps.card),"Qualcomm Venus video encoder")&&
   (caps.device_caps&(V4L2_CAP_VIDEO_M2M_MPLANE|V4L2_CAP_STREAMING))==(V4L2_CAP_VIDEO_M2M_MPLANE|V4L2_CAP_STREAMING)&&configure()&&allocate(in_,IN)&&allocate(out_,OUT);
 v4l2_format f{};f.type=IN;
 if(ok)ok=!xio(VIDIOC_G_FMT,&f)&&f.fmt.pix_mp.width==g.width&&f.fmt.pix_mp.height==g.height&&f.fmt.pix_mp.pixelformat==V4L2_PIX_FMT_NV12&&f.fmt.pix_mp.num_planes==1;
 if(ok){
  rawBytes_=f.fmt.pix_mp.plane_fmt[0].sizeimage;stride_=f.fmt.pix_mp.plane_fmt[0].bytesperline;scan_=align(g.height,32);
  ok=stride_==align(g.width,128)&&rawBytes_>=uint64_t(stride_)*(scan_+align(g.height/2,16))&&rawBytes_<=kMaxPlane;
  for(size_t i=0;i<in_.count;++i) ok=ok&&rawBytes_<=in_.slots[i].length;
 }
 for(size_t i=0;ok&&i<out_.count;++i)ok=enqueue(out_,i,0,0,false,0);
 if(ok){uint32_t t=OUT;ok=!xio(VIDIOC_STREAMON,&t);out_.streaming=ok;}
 if(ok){uint32_t t=IN;ok=!xio(VIDIOC_STREAMON,&t);in_.streaming=ok;}
 if(!ok){fault_=true;(void)close();return false;}
 return true;
}
bool Bridge::enqueue(Pool&p,size_t i,size_t bytes,int64_t pts,bool eos,uint64_t idx){
 if(i>=p.count||p.slots[i].busy||bytes>p.slots[i].length||pts<0)return false;
 v4l2_buffer b{};v4l2_plane pl{};pl.length=p.slots[i].length;pl.bytesused=bytes;
 b.type=p.type;b.memory=V4L2_MEMORY_MMAP;b.index=i;b.m.planes=&pl;b.length=1;b.field=V4L2_FIELD_NONE;
 b.timestamp.tv_sec=pts/1000000;b.timestamp.tv_usec=pts%1000000;
 if(xio(VIDIOC_QBUF,&b))return false;
 p.slots[i].busy=true;p.slots[i].eos=eos;p.slots[i].index=idx;return true;
}
size_t Bridge::available()const{size_t n=0;for(size_t i=0;i<in_.count;++i)if(!in_.slots[i].busy)++n;return n;}
size_t Bridge::pending()const{size_t n=0;for(size_t i=0;i<in_.count;++i)if(in_.slots[i].busy)++n;return n;}
bool Bridge::queue(const C2ConstGraphicBlock& block,uint64_t idx,int64_t t){
 if(!opened()||fault_||sentEos_||t<0)return false;
 for(size_t i=0;i<in_.count;++i)if(!in_.slots[i].busy){
  if(!copyGraphicToNv12(block,g_.width,g_.height,stride_,scan_,static_cast<uint8_t*>(in_.slots[i].p),rawBytes_)||!enqueue(in_,i,rawBytes_,t,false,idx)){fault_=true;return false;}
  return true;
 }
 return false;
}
bool Bridge::queueEos(){
 if(!opened()||fault_||sentEos_)return false;
 for(size_t i=0;i<in_.count;++i)if(!in_.slots[i].busy){sentEos_=enqueue(in_,i,0,0,true,0);if(!sentEos_)fault_=true;return sentEos_;}
 return false;
}
bool Bridge::pull(Pool&p,v4l2_buffer& b,v4l2_plane& pl,bool& present){
 b={};pl={};b.type=p.type;b.memory=V4L2_MEMORY_MMAP;b.length=1;b.m.planes=&pl;
 if(xio(VIDIOC_DQBUF,&b)<0){present=false;return errno==EAGAIN;}
 if(b.index>=p.count||!p.slots[b.index].busy||b.flags&V4L2_BUF_FLAG_ERROR||pl.data_offset>pl.bytesused||pl.bytesused>p.slots[b.index].length)return false;
 p.slots[b.index].busy=false;present=true;return true;
}
bool Bridge::output(Output& o,const uint8_t* p,size_t n,uint32_t flags,int64_t t){
 o.pts=t;o.key=flags&V4L2_BUF_FLAG_KEYFRAME;o.eos=flags&V4L2_BUF_FLAG_LAST;
 if(!n)return o.eos;
 bool vcl=false,headers=false;
 if(!annexB(p,n,g_.fourcc==V4L2_PIX_FMT_HEVC,vcl,headers))return false;
 if(!vcl){if(!headers||n>kMaxHeaders-headers_.size())return false;headers_.insert(headers_.end(),p,p+n);return !o.eos;}
 o.hasFrame=true;
 if(n>kMaxPlane-headers_.size())return false;
 o.bytes=std::move(headers_);headers_.clear();o.bytes.insert(o.bytes.end(),p,p+n);return true;
}
bool Bridge::pump(const std::function<void(uint64_t)>& ebd,const std::function<bool(Output&&)>& fbd){
 if(!opened()||fault_)return false;
 for(size_t i=0;i<in_.count;++i){
  v4l2_buffer b{};v4l2_plane pl{};bool has=false;
  if(!pull(in_,b,pl,has)){fault_=true;return false;}
  if(!has)break;
  const auto& s=in_.slots[b.index];
  if(s.eos){if(eosReturned_){fault_=true;return false;}eosReturned_=true;}else ebd(s.index);
 }
 for(size_t i=0;i<out_.count&&!last_;++i){
  v4l2_buffer b{};v4l2_plane pl{};bool has=false;
  if(!pull(out_,b,pl,has)){fault_=true;return false;}
  if(!has)break;
  if(b.timestamp.tv_sec<0||b.timestamp.tv_sec>INT64_MAX/1000000||b.timestamp.tv_usec<0||b.timestamp.tv_usec>=1000000||
     (b.timestamp.tv_sec==INT64_MAX/1000000&&b.timestamp.tv_usec>INT64_MAX%1000000)){fault_=true;return false;}
  int64_t t=int64_t(b.timestamp.tv_sec)*1000000+b.timestamp.tv_usec;
  Output o;
  if(!output(o,static_cast<const uint8_t*>(out_.slots[b.index].p)+pl.data_offset,pl.bytesused-pl.data_offset,b.flags,t)){fault_=true;return false;}
  last_=o.eos;
  if((o.hasFrame||o.eos)&&!fbd(std::move(o))){fault_=true;return false;}
  if(!last_&&!enqueue(out_,b.index,0,0,false,0)){fault_=true;return false;}
 }
 return true;
}
bool Bridge::releasePool(Pool&p){
 bool ok=true;
 if(p.streaming){uint32_t t=p.type;if(xio(VIDIOC_STREAMOFF,&t))ok=false;p.streaming=false;}
 for(size_t i=0;i<p.count;++i)if(p.slots[i].p){if(munmap(p.slots[i].p,p.slots[i].length))ok=false;p.slots[i]={};}
 if(p.count){v4l2_requestbuffers r{};r.type=p.type;r.memory=V4L2_MEMORY_MMAP;if(xio(VIDIOC_REQBUFS,&r))ok=false;p.count=0;}
 return ok;
}
bool Bridge::close(){
 if(fd_<0)return !fault_;
 bool out=releasePool(out_),in=releasePool(in_),done=!::close(fd_);fd_=-1;
 fault_|=!out||!in||!done;return !fault_;
}
}
