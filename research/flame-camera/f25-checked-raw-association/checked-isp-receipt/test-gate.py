from pathlib import Path
import subprocess,os,sys
if len(sys.argv)!=6:
    raise SystemExit("usage: test-gate.py CANDIDATE_SOURCE BASE_SOURCE GENERATED_BUILD ORIGINAL_ANDROID_BUILD OUT")
source,base,generated,android,d=map(lambda x:Path(x).resolve(),sys.argv[1:]); d.mkdir(parents=True,exist_ok=True)
h=(source/'include/libcamera/internal/software_isp/software_isp.h').read_text()
s=(source/'src/libcamera/software_isp/software_isp.cpp').read_text()
decl=h[h.index('\tstruct PendingIspFrame {'):h.index('\tvoid setSensorCtrls')]
# include declarations manually, state types/data exactly extracted.
src=s[s.index('void SoftwareIsp::kickChecked()'):s.index('void SoftwareIsp::saveIspParams()')]
stats=s[s.index('void SoftwareIsp::processStats('):s.index('/**\n * \\brief Check the validity')]
# Use equivalent test boundary names but exact method bodies; no simplification.
mock=r'''
#include <algorithm>
#include <cassert>
#include <chrono>
#include <deque>
#include <iostream>
#include <optional>
#include <vector>
#include "libcamera/internal/software_isp/flame_isp_receipt.h"
#define LOG(...) std::cerr
#define ASSERT(x) assert(x)
#define FLAME_CAMERA_ANDROID 1
namespace test {
using libcamera::DebayerParams;
namespace flame = libcamera::flame;
namespace ipa = libcamera::ipa;
using libcamera::Span;
using libcamera::ControlTypeFloat;
using libcamera::ControlTypeInteger32;
constexpr unsigned V4L2_CID_EXPOSURE=50,V4L2_CID_ANALOGUE_GAIN=51;
namespace controls {
struct Id{unsigned n;unsigned id()const{return n;}};
constexpr Id ColourGains{1}, ExposureTime{2}, AnalogueGain{3}, SensorBlackLevels{4}, SensorTimestamp{5};
}
struct FakeValue {
 bool array;
 float f[2]={1,1};
 int32_t i=1;
 bool wrong=false;
 auto type()const{return array&&!wrong?ControlTypeFloat:ControlTypeInteger32;}
 bool isArray()const{return array;}
 size_t numElements()const{return array?2:1;}
 template<class T> T get()const {
   if constexpr(std::is_same_v<T,int32_t>)return i;
   else return T{f,2};
 }
};
struct ControlList {
 bool badMetadata=false,badFeedback=false,badGain=false,badType=false;
 bool contains(unsigned id) const {if(id==1)return !badMetadata;if(id>=50)return !badFeedback;return false;}
 size_t size()const{return badFeedback?0:2;}
 FakeValue get(unsigned id)const{
   FakeValue v{id==1};if(badGain&&id==1)v.f[0]=2;v.wrong=badType;return v;
 }
};
struct FrameMetadata {
 enum Status{FrameSuccess,FrameError,FrameCancelled};
 Status status=FrameSuccess;
 uint32_t sequence=9;
 uint64_t timestamp=1200;
 struct Plane { size_t bytesused=99; };
 std::vector<Plane> ps{Plane{}};
 auto &planes(){return ps;}
};
struct FrameBuffer {
 int id;
 FrameMetadata m;
 FrameBuffer *_d(){return this;}
 const FrameMetadata &metadata()const{return m;}
 FrameMetadata &metadata(){return m;}
};
struct Timer { bool on=false; template<class T> void start(T){on=true;} void stop(){on=false;} };
struct Signal {
 std::vector<int> *events; int kind;
 void emit(uint32_t frame,const ControlList &){events->push_back(kind*1000+frame);}
 void emit(const ControlList &){events->push_back(kind*1000);}
 void emit(FrameBuffer *b){events->push_back(kind*1000+b->id);}
};
struct IPA {
 std::vector<std::pair<uint64_t,uint32_t>> calls,stats;
 void computeParamsChecked(uint64_t e,uint32_t f){calls.emplace_back(e,f);}
 void processStatsChecked(uint64_t e,uint32_t f,uint32_t b,const ControlList &){assert(!b);stats.emplace_back(e,f);}
 void processStats(uint32_t,uint32_t,const ControlList &){assert(false);}
};
constexpr int ConnectionTypeQueued=0;
struct DebayerCpu {
 int dispatch=0; DebayerParams last{};
 void processWithRaw(uint32_t,FrameBuffer *,FrameBuffer *,FrameBuffer *,DebayerParams){}
 template<class M> void invokeMethod(M,int,uint32_t,FrameBuffer *,FrameBuffer *,FrameBuffer *,DebayerParams p){dispatch++;last=p;}
};
class SoftwareIsp {
public:
 void kickChecked();
 void saveCheckedParams(const ipa::soft::FlameIspReceipt &);
 void saveCheckedStats(uint64_t,uint32_t,bool,const ControlList &,const ControlList &);
 void checkedTimeout(); void failChecked(); void finishChecked();
 bool checkedOutput(FrameBuffer *); bool checkedInput(FrameBuffer *);
 void returnChecked(bool,bool);
 void processStats(uint32_t,uint32_t,const ControlList &);
'''
tail=r'''
 bool ccmEnabled_=false;
 std::vector<int> events;
 Signal metadataReady{&events,1},setSensorControls{&events,2},outputBufferReady{&events,3},inputBufferReady{&events,4};
 IPA pipa; IPA *ipa_=&pipa;
 DebayerCpu deb; DebayerCpu *debayer_=&deb;
 SoftwareIsp(){checkedConfigured_=true;checkedAccepting_=true;checkedEpoch_=7;}
 void enqueue(uint32_t f,FrameBuffer *in,FrameBuffer *raw,FrameBuffer *out){
    PendingIspFrame p{};p.frame=f;p.input=in;p.raw=raw;p.processed=out;
    checkedPending_.push_back(p);kickChecked();
 }
};
'''
tests=r'''
static ipa::soft::FlameIspReceipt make(uint64_t ep,uint32_t frame)
{
 ipa::soft::FlameIspReceipt r;r.epoch=ep;r.frame=frame;r.redGain=r.greenGain=r.blueGain=1;r.black=16;
 DebayerParams p{};p.red[23]=123;assert(flame::encodeIspReceipt(p,r));return r;
}
static void successful(bool statsFirst)
{
 SoftwareIsp s;FrameBuffer in1{1},r1{2},o1{3},in2{4},o2{5};
 s.enqueue(10,&in1,&r1,&o1);s.enqueue(11,&in2,nullptr,&o2);
 assert(s.pipa.calls.size()==1&&s.deb.dispatch==0);
 s.saveCheckedParams(make(6,10));assert(!s.deb.dispatch);
 s.saveCheckedParams(make(7,10));assert(s.deb.dispatch==1&&s.deb.last.red[23]==123);
 s.processStats(10,0,{});assert(s.pipa.stats.size()==1);
 if(statsFirst)s.saveCheckedStats(7,10,true,{},{});
 assert(s.checkedOutput(&r1));assert(s.checkedOutput(&o1));
 assert(s.events.empty()&&s.pipa.calls.size()==1);
 assert(s.checkedInput(&in1));
 if(!statsFirst){
   assert(s.events.empty()&&s.pipa.calls.size()==1);
   s.saveCheckedStats(7,10,true,{},{});
 }
 assert((s.events==std::vector<int>{1010,2000,3002,3003,4001}));
 assert(s.pipa.calls.size()==2&&s.pipa.calls.back().second==11);
 s.saveCheckedParams(make(7,11));assert(s.deb.dispatch==2);
 s.processStats(11,0,{});
 s.checkedOutput(&o2);s.checkedInput(&in2);
 s.saveCheckedStats(6,11,true,{},{});assert(s.checkedPending_.size()==1);
 s.saveCheckedStats(7,11,true,{},{});
 assert(s.checkedPending_.empty()&&!s.checkedTimer_.on);
 assert((s.events==std::vector<int>{1010,2000,3002,3003,4001,1011,2000,3005,4004}));
}
static void badParams(int mode)
{
 SoftwareIsp s;FrameBuffer in{1},r{2},o{3};
 s.enqueue(1,&in,&r,&o);
 if(mode==0)s.checkedTimeout();
 else if(mode==1)s.saveCheckedParams(make(7,2));
 else { auto x=make(7,1);x.rgb.pop_back();s.saveCheckedParams(x); }
 assert(s.checkedFault_&&!s.deb.dispatch&&s.checkedPending_.empty());
 assert((s.events==std::vector<int>{3002,3003,4001}));
 assert(r.m.status==FrameMetadata::FrameError&&o.m.status==FrameMetadata::FrameError);
 assert(r.m.ps[0].bytesused==0&&o.m.ps[0].bytesused==0);
}
static void workerFault(int mode)
{
 SoftwareIsp s;FrameBuffer in{1},r{2},o{3},in2{4},o2{5};
 s.enqueue(1,&in,&r,&o);s.enqueue(2,&in2,nullptr,&o2);
 s.saveCheckedParams(make(7,1));assert(s.deb.dispatch==1);
 if(mode==0)s.checkedTimeout();
 else if(mode==1){s.processStats(1,0,{});s.saveCheckedStats(7,1,false,{},{});}
 else if(mode==2){s.processStats(1,0,{});s.processStats(1,0,{});}
 else if(mode==3){s.processStats(1,0,{});s.saveCheckedStats(7,2,true,{},{});}
 else if(mode==4){s.processStats(1,0,{});r.m.status=FrameMetadata::FrameError;}
 else if(mode==5){s.processStats(1,0,{});s.checkedOutput(&r);s.checkedOutput(&r);}
 else {s.processStats(1,0,{}); ControlList m{},f{}; if(mode==6)m.badMetadata=true;if(mode==7)f.badFeedback=true;if(mode==8)m.badGain=true;if(mode==9)m.badType=true;s.saveCheckedStats(7,1,true,m,f);}
 assert(s.events.empty());
 if(mode!=5)s.checkedOutput(&r);
 s.checkedOutput(&o);
 s.checkedInput(&in);
 assert(s.checkedFault_&&s.deb.dispatch==1&&s.checkedPending_.empty());
 assert((s.events==std::vector<int>{3002,3003,4001,3005,4004}));
 assert(o.m.status==FrameMetadata::FrameError&&o2.m.status==FrameMetadata::FrameError);
}
int run()
{
 successful(false);successful(true);
 for(int i=0;i<3;i++)badParams(i);
 for(int i=0;i<10;i++)workerFault(i);
 // after stop begin, no async reply may dispatch a retained buffer.
 SoftwareIsp s;FrameBuffer in{1},o{2};
 s.enqueue(1,&in,nullptr,&o);s.checkedAccepting_=false;
 s.saveCheckedParams(make(7,1));assert(!s.deb.dispatch&&s.events.empty());
 s.returnChecked(false,true);assert(o.m.status==FrameMetadata::FrameCancelled&&in.m.status==FrameMetadata::FrameCancelled);
 std::cout<<"\nPASS actual checked ISP state-machine bodies: 16 scenarios, both reply orders, stale epoch, wrong frame, malformed LUT, invalid stats, duplicate, timeout, buffer ownership, stop\n";
 return 0;
}
}
int main(){return test::run();}
'''
cpp=d/'test_gate.cpp';cpp.write_text(mock+decl+tail+src+stats+tests)
cmd=['g++','-std=c++17','-Wall','-Wextra','-Werror','-Wno-missing-field-initializers','-fsanitize=address,undefined','-O1','-g','-DLIBCAMERA_BASE_PRIVATE','-I'+str(source/'include'),'-I'+str(generated/'include'),'-I'+str(android/'include'),'-I'+str(base/'include'),'-I'+str(android/'include/libcamera/ipa'),'-I'+str(base/'include/libcamera/ipa'),str(cpp),'-o',str(d/'test_gate')]
subprocess.run(cmd,check=True)
subprocess.run([str(d/'test_gate')],check=True,env={**os.environ,"ASAN_OPTIONS":"detect_leaks=0"})
