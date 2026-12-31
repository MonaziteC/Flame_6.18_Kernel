#pragma once
#include <linux/videodev2.h>
#include <cassert>
#include <cstdint>
#include <cstring>
#include <cerrno>
#include <functional>
#include <memory>
#include <optional>
#include <queue>
#include <vector>
#include <set>
#include <algorithm>
#include <cstdio>
#include <string>
#include <map>
#include <utility>
#define FROM_HERE 0
#define C2_OK 0
#define ALOGE(...) do {} while(0)
#define ALOGI(...) do {} while(0)
template<class T> using scoped_refptr=std::shared_ptr<T>;
namespace base {
template<class Sig,bool Once> struct Callback;
template<class R,class...A,bool Once> struct Callback<R(A...),Once> {
 std::function<R(A...)> f;
 Callback()=default; template<class F> Callback(F&& x):f(std::forward<F>(x)){}
 Callback(Callback&&)=default; Callback&operator=(Callback&&)=default;
 explicit operator bool()const{return bool(f);}
 R Run(A...a){if constexpr(Once){auto call=std::move(f);f={};return call(std::forward<A>(a)...);}else return f(std::forward<A>(a)...);}
};
template<class F> using OnceCallback=Callback<F,true>;
template<class F> using RepeatingCallback=Callback<F,false>;
template<class T> struct WeakPtr { T *p=nullptr; std::weak_ptr<int> token; };
template<class T> struct WeakPtrFactory {
 T*p; std::shared_ptr<int> token=std::make_shared<int>(1);
 explicit WeakPtrFactory(T*q):p(q){} WeakPtr<T> GetWeakPtr(){return {p,token};}
 void InvalidateWeakPtrs(){token=std::make_shared<int>(1);}
};
template<class T> auto WrapUnique(T*p){return std::unique_ptr<T>(p);}
template<class T,class R,class...A> auto BindOnce(R(T::*m)(A...),WeakPtr<T> w){
 return [m,w](A...a){if(!w.token.expired())(w.p->*m)(std::forward<A>(a)...);};
}
struct TimeDelta {static int FromMilliseconds(int t){return t;}};
struct SequencedTaskRunner {
 std::queue<std::function<void()>> tasks; bool failNext=false;
 template<class F> bool PostDelayedTask(int,F&& f,int){if(failNext){failNext=false;return false;}tasks.emplace(std::forward<F>(f));return true;}
 bool run(){if(tasks.empty())return false;auto t=std::move(tasks.front());tasks.pop();t();return true;}
};
}
namespace android {
namespace ui {struct Size {int width=0,height=0; Size()=default; Size(int w,int h):width(w),height(h){} };}
struct Rect {int w=0,h=0;Rect()=default;Rect(int a,int b):w(a),h(b){}int width()const{return w;}int height()const{return h;}};
struct Fourcc{static constexpr uint32_t NV12=V4L2_PIX_FMT_NV12;};
enum class VideoCodec{H264,HEVC}; enum class HalPixelFormat {YCBCR_420_888};
struct C2Fence{bool bad=false;int wait(int64_t){return bad?-1:0;}};
struct C2ReadView{const uint8_t*p; size_t n;bool bad;int error(){return bad?-1:0;}const uint8_t*data(){return p;}size_t capacity(){return n;}};
struct Block {
 std::vector<uint8_t> data;size_t off=3;bool bad=false;size_t size()const{return data.size()-off;}size_t offset()const{return off;}
 C2Fence fence()const{return {bad};} struct Acquire{C2ReadView v;int wait(int64_t){return v.error();}C2ReadView get(){return v;}};
 Acquire map(){return {{data.data()+off,size(),bad}};}
};
struct ConstBitstreamBuffer {int32_t id;Block dmabuf;size_t offset,size;bool expectsFrame=true;};
struct MockState; inline bool gBadCopy=false,gBadFrame=false,gNoLast=false,gDrcTwice=false,gStreamoffFail=false;inline int gCopies=0,gQbuf=0,gCloses=0,gOpens=0,gCaptureQ=0;inline unsigned gInputValue=0;
inline int gEventEmpty=EAGAIN,gSourceDelay=0,gEventError=0,gCaptureMin=2,gFreeFail=0,gUnmapFail=0;
inline bool gNoEos=false,gBufferError=false,gOffsetLast=false;
inline unsigned gEmptyEvents=0;inline std::vector<std::vector<uint8_t>> gActualInput;inline std::vector<size_t> gStreamonPrequeued;inline std::vector<int> gTeardown;
struct VideoFrame {
 int id=-1; uint8_t val=0;
 bool copyVenusMmap(const void*p,size_t n,size_t used,size_t off,uint32_t w,uint32_t h,uint32_t stride,uint32_t vw,uint32_t vh) const {if(gBadCopy||!p||used>n||off>=used||w!=vw||h!=vh||!stride)return false;const_cast<VideoFrame*>(this)->val=((const uint8_t*)p)[off];++gCopies;return true;}
 void setBitstreamId(int i){id=i;}void setVisibleRect(Rect){}
};
struct VideoFramePool {
 using FrameWithBlockId=std::pair<std::unique_ptr<VideoFrame>,uint32_t>;
 using CB=std::function<void(std::optional<FrameWithBlockId>)>;
 std::shared_ptr<base::SequencedTaskRunner> runner;
 explicit VideoFramePool(std::shared_ptr<base::SequencedTaskRunner> r):runner(r){}
 bool getVideoFrame(CB cb){runner->PostDelayedTask(0,[cb=std::move(cb)]()mutable{if(gBadFrame)cb(std::nullopt);else cb(FrameWithBlockId{std::make_unique<VideoFrame>(),0});},1);return true;}
};
struct VideoDecoder {
 enum class DecodeStatus{kOk,kAborted,kError};using GetPoolCB=base::RepeatingCallback<std::unique_ptr<VideoFramePool>(const ui::Size&,HalPixelFormat,size_t)>;using DecodeCB=base::OnceCallback<void(DecodeStatus)>;using OutputCB=base::RepeatingCallback<void(std::unique_ptr<VideoFrame>)>;using ErrorCB=base::RepeatingCallback<void()>;
 virtual ~VideoDecoder()=default;virtual void decode(std::unique_ptr<ConstBitstreamBuffer>,DecodeCB)=0;virtual void drain(DecodeCB)=0;virtual void flush()=0;virtual bool stop()=0;
};
struct Slot {std::vector<uint8_t> mem;timeval ts{};size_t used=0,offset=0;bool last=false,error=false;};
struct MockState {bool stopped=false,source=false,eos=false,activeIn=false,activeCap=false;unsigned eventPolls=0;std::queue<uint32_t> events;std::queue<std::pair<timeval,uint8_t>> frames;};
struct V4L2Queue;
struct V4L2WritableBufferRef {
 V4L2Queue*q;size_t i;V4L2WritableBufferRef(V4L2Queue*qq,size_t j):q(qq),i(j){}
 V4L2WritableBufferRef(V4L2WritableBufferRef&&o):q(o.q),i(o.i){o.q=nullptr;}
 V4L2WritableBufferRef(const V4L2WritableBufferRef&)=delete;~V4L2WritableBufferRef();size_t getPlaneSize(size_t)const;void*getPlaneMapping(size_t);void setPlaneBytesUsed(size_t,size_t);void setPlaneDataOffset(size_t,size_t);void setTimeStamp(timeval);bool queueMMap()&&;
};
struct V4L2ReadableBuffer {
 V4L2Queue*q;size_t i;Slot* b;~V4L2ReadableBuffer();size_t planesCount()const{return 1;}bool isLast()const{return b->last;}bool isError()const{return b->error;}timeval getTimeStamp()const{return b->ts;}size_t getPlaneBytesUsed(size_t)const{return b->used;}size_t getPlaneDataOffset(size_t)const{return b->offset;}size_t getPlaneSize(size_t)const{return b->mem.size();}const void*getPlaneMapping(size_t)const{return b->mem.data();}size_t bufferId()const{return i;}
}; using V4L2ReadableBufferRef=std::shared_ptr<V4L2ReadableBuffer>;
struct V4L2Queue {
 std::shared_ptr<MockState>s;bool input,streaming=false;v4l2_format format{};std::vector<Slot> slots;std::set<size_t> free,queued;
 V4L2Queue(std::shared_ptr<MockState> p,bool in):s(p),input(in){}
 std::optional<v4l2_format> setFormat(uint32_t p,ui::Size resolution,size_t n,uint32_t=0){auto& f=format.fmt.pix_mp;f.width=resolution.width;f.height=resolution.height;f.pixelformat=p;f.num_planes=1;f.plane_fmt[0].bytesperline=384;f.plane_fmt[0].sizeimage=input?std::max<size_t>(n,262144):126976;return format;}
 auto getFormat(){return std::make_pair(std::optional<v4l2_format>(format),0);}
 size_t allocateBuffers(size_t n,v4l2_memory m){assert(m==V4L2_MEMORY_MMAP);slots.resize(n);for(size_t i=0;i<n;++i){slots[i].mem.resize(format.fmt.pix_mp.plane_fmt[0].sizeimage);free.insert(i);}return n;}
 bool streamon(){assert(!queued.empty());streaming=true;if(input){s->activeIn=true;gStreamonPrequeued.push_back(queued.size());}else s->activeCap=true;if(input&&!s->source&&!gSourceDelay){s->source=true;s->events.push(V4L2_EVENT_SOURCE_CHANGE);if(gDrcTwice)s->events.push(V4L2_EVENT_SOURCE_CHANGE);}return true;}
 bool streamoff(){gTeardown.push_back(input?2:1);if(gStreamoffFail)return false;streaming=false;if(input)s->activeIn=false;else s->activeCap=false;for(auto i:queued)free.insert(i);queued.clear();return true;}
 bool unmapMmapBuffersForRelease(){if(slots.empty())return true;assert(!s->activeIn&&!s->activeCap&&!streaming&&queued.empty()&&free.size()==slots.size());gTeardown.push_back(input?7:6);return gUnmapFail!=(input?2:1);}
 bool deallocateBuffers(){if(slots.empty())return true;assert(!s->activeIn&&!s->activeCap&&!streaming&&queued.empty());gTeardown.push_back(input?4:3);if(gFreeFail==(input?2:1))return false;slots.clear();free.clear();return true;}
 bool isStreaming()const{return streaming;}size_t queuedBuffersCount()const{return queued.size();}size_t allocatedBuffersCount()const{return slots.size();}
 std::optional<V4L2WritableBufferRef>getFreeBuffer(size_t i){if(!free.erase(i))return {};return V4L2WritableBufferRef{this,i};}
 std::optional<V4L2WritableBufferRef>getFreeBuffer(){if(free.empty())return {};return getFreeBuffer(*free.begin());}
 std::pair<bool,V4L2ReadableBufferRef>dequeueBuffer(){if(queued.empty()||!streaming)return {true,{}};if(gBufferError){errno=ENOENT;return {false,{}};}auto i=*queued.begin();auto &b=slots[i];if(!input){if(s->frames.empty()){if(!s->stopped||gNoLast)return {true,{}};b.used=gOffsetLast?8:0;b.offset=b.used;b.last=true;}else{auto f=s->frames.front();s->frames.pop();b.ts=f.first;b.mem[0]=f.second;b.used=b.mem.size();b.error=gBadFrame;b.last=false;}}queued.erase(i);return {true,V4L2ReadableBufferRef(new V4L2ReadableBuffer{this,i,&b})};}
};
inline size_t V4L2WritableBufferRef::getPlaneSize(size_t)const{return q->slots[i].mem.size();}inline void*V4L2WritableBufferRef::getPlaneMapping(size_t){return q->slots[i].mem.data();}inline void V4L2WritableBufferRef::setPlaneBytesUsed(size_t,size_t n){q->slots[i].used=n;}inline void V4L2WritableBufferRef::setPlaneDataOffset(size_t,size_t n){q->slots[i].offset=n;}inline void V4L2WritableBufferRef::setTimeStamp(timeval ts){q->slots[i].ts=ts;}
inline bool V4L2WritableBufferRef::queueMMap()&&{auto &b=q->slots[i];assert(q->queued.insert(i).second);if(q->input){assert(b.used&&b.offset==0);q->s->frames.push({b.ts,b.mem[0]});gInputValue=b.mem[0];gActualInput.emplace_back(b.mem.begin(),b.mem.begin()+b.used);++gQbuf;}else{++gCaptureQ;}q=nullptr;return true;}
inline V4L2WritableBufferRef::~V4L2WritableBufferRef(){if(q)q->free.insert(i);}
inline V4L2ReadableBuffer::~V4L2ReadableBuffer(){q->free.insert(i);}
struct V4L2Device {
 enum class Type{kDecoder};std::shared_ptr<MockState>s=std::make_shared<MockState>();
 static std::shared_ptr<V4L2Device>create(uint32_t){return std::make_shared<V4L2Device>();}
 bool open(Type,uint32_t){++gOpens;return true;}bool hasCapabilities(uint32_t){return true;}
 auto getQueue(v4l2_buf_type t){return std::make_shared<V4L2Queue>(s,t==V4L2_BUF_TYPE_VIDEO_OUTPUT_MPLANE);}
 int ioctl(unsigned long op,void* v){switch(op){case VIDIOC_SUBSCRIBE_EVENT:case VIDIOC_TRY_DECODER_CMD:return 0;case VIDIOC_G_SELECTION:{auto*r=(v4l2_selection*)v;r->r.width=320;r->r.height=192;return 0;}case VIDIOC_G_CTRL:((v4l2_control*)v)->value=gCaptureMin;return 0;case VIDIOC_DQEVENT:if(gEventError){errno=gEventError;return -1;}if(!s->source&&s->activeIn&&gSourceDelay&&++s->eventPolls>=unsigned(gSourceDelay)){s->source=true;s->events.push(V4L2_EVENT_SOURCE_CHANGE);}if(s->events.empty()){++gEmptyEvents;errno=gEventEmpty;return -1;}((v4l2_event*)v)->type=s->events.front();s->events.pop();((v4l2_event*)v)->u.src_change.changes=V4L2_EVENT_SRC_CH_RESOLUTION;return 0;case VIDIOC_DECODER_CMD:s->stopped=true;if(!gNoEos)s->events.push(V4L2_EVENT_EOS);return 0;default:return -1;}}
 bool closeMmapDecoderSession(){++gCloses;gTeardown.push_back(5);return true;}
};
}
