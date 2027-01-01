/* SPDX-License-Identifier: BSD-3-Clause
 * C2 encoder qualification source. Not registered in current R15 vendor.
 * Fixed measured tuples, ordinary C2 graphic input -> native Venus -> linear output.
 */
#include "FlameEncoderFactory.h"
#include <C2PlatformSupport.h>
#include <SimpleC2Interface.h>
#include <C2Work.h>
#include <sys/system_properties.h>
#include <sys/utsname.h>
#include <unistd.h>
#include <fcntl.h>
#include <errno.h>
#include <algorithm>
#include <atomic>
#include <chrono>
#include <condition_variable>
#include <cstring>
#include <deque>
#include <list>
#include <map>
#include <mutex>
#include <set>
#include <thread>
namespace android::flame_encoder {
namespace {
constexpr const char* kEnable="vendor.flame.venus.encoder.enable";
constexpr const char* kDecision="vendor.flame.venus.encoder.decision";
constexpr const char* kNativeDigest="vendor.flame.venus.encoder.proof_sha256";
std::string prop(const char* key){char v[PROP_VALUE_MAX]={};int n=__system_property_get(key,v);return n>0?std::string(v,n):std::string{};}
bool hash64(const char* a){if(!a||std::strlen(a)!=64)return false;return std::all_of(a,a+64,[](char c){return (c>='0'&&c<='9')||(c>='a'&&c<='f');});}
bool validProof(const Proof& p){
 if(!p.name||!p.kernelRelease||!hash64(p.nativeReceiptSha256)||!hash64(p.kernelNotesSha256)||!hash64(p.coreModuleSha256)||!hash64(p.decoderModuleSha256)||!hash64(p.encoderModuleSha256)||!isQualificationGeometry(p.geometry))return false;
 std::string prefix=p.geometry.fourcc==V4L2_PIX_FMT_H264?"c2.flame.venus.avc.encoder":"c2.flame.venus.hevc.encoder";
 return p.name==prefix||p.name==prefix+"."+std::to_string(p.geometry.width)+"x"+std::to_string(p.geometry.height);
}
const Proof* findProof(const std::string& name){
 const Proof*p=nullptr;
 for(const auto& q:approvedNativeProofs())if(validProof(q)&&name==q.name){if(p)return nullptr;p=&q;}
 return p;
}
std::string serviceToken(){
 int fd=open("/proc/self/stat",O_RDONLY|O_CLOEXEC|O_NOFOLLOW);if(fd<0)return {};
 char buf[4096];ssize_t n;do{n=read(fd,buf,sizeof buf);}while(n<0&&errno==EINTR);
 int rc=close(fd);if(n<=0||n>=ssize_t(sizeof buf)||rc)return {};
 std::string s(buf,n);auto pos=s.rfind(") ");if(pos==std::string::npos)return {};pos+=2;
 for(unsigned i=3;i<22;++i){auto x=s.find(' ',pos);if(x==std::string::npos||x==pos)return {};pos=x+1;}
 auto e=s.find(' ',pos);if(e==std::string::npos||e==pos||e-pos>20)return {};
 auto ticks=s.substr(pos,e-pos);
 if(ticks[0]=='0'||!std::all_of(ticks.begin(),ticks.end(),[](char c){return c>='0'&&c<='9';}))return {};
 return std::to_string(getpid())+":"+ticks;
}
std::string authorizedNode(const Proof& p){
 utsname u{};auto suffix=prop("ro.boot.slot_suffix");std::string token=serviceToken();
 if(!validProof(p)||token.empty()||geteuid()!=1046||uname(&u)||std::strcmp(u.release,p.kernelRelease)||
    prop("ro.product.vendor.device")!="flame"||(suffix!="_b"&&suffix!="b")||prop("sys.boot_completed")!="1"||prop(kEnable)!="1"||prop(kNativeDigest)!=p.nativeReceiptSha256)return {};
 const std::string d=prop(kDecision),end=":"+token;
 if(d.rfind("ready:",0)!=0||!d.ends_with(end)||d.size()<=6+end.size())return {};
 auto node=d.substr(6,d.size()-6-end.size());
 if(node.rfind("video",0)!=0||node.size()<6||node.size()>8||
    !std::all_of(node.begin()+5,node.end(),[](char c){return c>='0'&&c<='9';}))return {};
 return "/dev/"+node;
}
class FixedInterface final:public C2InterfaceHelper {
public:
 FixedInterface(const std::shared_ptr<C2ReflectorHelper>& r,const Proof& p):C2InterfaceHelper(r){
  setDerivedInstance(this);
  const auto& g=p.geometry;
  bool avc=g.fourcc==V4L2_PIX_FMT_H264;
  addParameter(DefineParam(kind,C2_PARAMKEY_COMPONENT_KIND).withConstValue(new C2ComponentKindSetting(C2Component::KIND_ENCODER)).build());
  addParameter(DefineParam(domain,C2_PARAMKEY_COMPONENT_DOMAIN).withConstValue(new C2ComponentDomainSetting(C2Component::DOMAIN_VIDEO)).build());
  addParameter(DefineParam(inputMime,C2_PARAMKEY_INPUT_MEDIA_TYPE).withConstValue(AllocSharedString<C2PortMediaTypeSetting::input>("video/raw")).build());
  addParameter(DefineParam(outputMime,C2_PARAMKEY_OUTPUT_MEDIA_TYPE).withConstValue(AllocSharedString<C2PortMediaTypeSetting::output>(avc?"video/avc":"video/hevc")).build());
  addParameter(DefineParam(inputType,C2_PARAMKEY_INPUT_STREAM_BUFFER_TYPE).withConstValue(new C2StreamBufferTypeSetting::input(0u,C2BufferData::GRAPHIC)).build());
  addParameter(DefineParam(outputType,C2_PARAMKEY_OUTPUT_STREAM_BUFFER_TYPE).withConstValue(new C2StreamBufferTypeSetting::output(0u,C2BufferData::LINEAR)).build());
  addParameter(DefineParam(size,C2_PARAMKEY_PICTURE_SIZE).withConstValue(new C2StreamPictureSizeInfo::input(0u,g.width,g.height)).build());
  addParameter(DefineParam(profile,C2_PARAMKEY_PROFILE_LEVEL).withConstValue(new C2StreamProfileLevelInfo::output(0u,
   avc?C2Config::PROFILE_AVC_CONSTRAINED_BASELINE:C2Config::PROFILE_HEVC_MAIN,avc?C2Config::LEVEL_AVC_3_1:C2Config::LEVEL_HEVC_MAIN_3_1)).build());
  addParameter(DefineParam(rate,C2_PARAMKEY_FRAME_RATE).withConstValue(new C2StreamFrameRateInfo::output(0u,float(g.fps))).build());
  addParameter(DefineParam(bitrate,C2_PARAMKEY_BITRATE).withConstValue(new C2StreamBitrateInfo::output(0u,g.bitrate)).build());
  addParameter(DefineParam(mode,C2_PARAMKEY_BITRATE_MODE).withConstValue(new C2StreamBitrateModeTuning::output(0u,C2Config::BITRATE_CONST)).build());
  addParameter(DefineParam(usage,C2_PARAMKEY_INPUT_STREAM_USAGE).withConstValue(new C2StreamUsageTuning::input(0u,C2MemoryUsage::CPU_READ)).build());
  addParameter(DefineParam(syncInterval,C2_PARAMKEY_SYNC_FRAME_INTERVAL).withConstValue(new C2StreamSyncFrameIntervalTuning::output(0u,1000000)).build());
  C2Allocator::id_t ia[]={C2PlatformAllocatorStore::GRALLOC},oa[]={C2PlatformAllocatorStore::BLOB};
  C2BlockPool::local_id_t pools[]={C2BlockPool::BASIC_LINEAR};
  addParameter(DefineParam(inputAlloc,C2_PARAMKEY_INPUT_ALLOCATORS).withConstValue(C2PortAllocatorsTuning::input::AllocShared(ia)).build());
  addParameter(DefineParam(outputAlloc,C2_PARAMKEY_OUTPUT_ALLOCATORS).withConstValue(C2PortAllocatorsTuning::output::AllocShared(oa)).build());
  addParameter(DefineParam(outputPools,C2_PARAMKEY_OUTPUT_BLOCK_POOLS).withConstValue(C2PortBlockPoolsTuning::output::AllocShared(pools)).build());
 }
private:
 std::shared_ptr<C2ComponentKindSetting> kind;
 std::shared_ptr<C2ComponentDomainSetting> domain;
 std::shared_ptr<C2PortMediaTypeSetting::input> inputMime;
 std::shared_ptr<C2PortMediaTypeSetting::output> outputMime;
 std::shared_ptr<C2StreamBufferTypeSetting::input> inputType;
 std::shared_ptr<C2StreamBufferTypeSetting::output> outputType;
 std::shared_ptr<C2StreamPictureSizeInfo::input> size;
 std::shared_ptr<C2StreamProfileLevelInfo::output> profile;
 std::shared_ptr<C2StreamFrameRateInfo::output> rate;
 std::shared_ptr<C2StreamBitrateInfo::output> bitrate;
 std::shared_ptr<C2StreamBitrateModeTuning::output> mode;
 std::shared_ptr<C2StreamUsageTuning::input> usage;
 std::shared_ptr<C2StreamSyncFrameIntervalTuning::output> syncInterval;
 std::shared_ptr<C2PortAllocatorsTuning::input> inputAlloc;
 std::shared_ptr<C2PortAllocatorsTuning::output> outputAlloc;
 std::shared_ptr<C2PortBlockPoolsTuning::output> outputPools;
};
// Exact Annex B parameter-set extraction; no codec-config bytes fabricated.
bool makeCsd(const std::vector<uint8_t>& bytes,bool hevc,std::unique_ptr<C2StreamInitDataInfo::output>& csd){
 std::map<unsigned,std::pair<size_t,size_t>> parameter;
 std::vector<std::pair<size_t,size_t>> starts;
 for(size_t i=0;i+3<bytes.size();){
  if(bytes[i]||bytes[i+1]||(bytes[i+2]!=1&&(bytes[i+2]||i+4>=bytes.size()||bytes[i+3]!=1))){++i;continue;}
  const size_t d=i+(bytes[i+2]==1?3:4);if(d>=bytes.size())return false;
  starts.emplace_back(i,d);i=d+1;
 }
 for(size_t i=0;i<starts.size();++i){
  const auto [off,d]=starts[i];size_t end=i+1<starts.size()?starts[i+1].first:bytes.size();
  if(end<=d)return false;
  unsigned t=hevc?(bytes[d]>>1)&63:bytes[d]&31;
  if((hevc&&t>=32&&t<=34)||(!hevc&&(t==7||t==8)))parameter[t]={d,end};
 }
 if(parameter.size()!=(hevc?3u:2u))return false;
 size_t n=0;for(const auto& [k,r]:parameter){if(n>65532||r.second-r.first>65536-n-4)return false;n+=4+r.second-r.first;}
 csd=C2StreamInitDataInfo::output::AllocUnique(n,0u);if(!csd)return false;size_t pos=0;
 for(const auto& [k,r]:parameter){const uint8_t code[]={0,0,0,1};std::memcpy(csd->m.value+pos,code,4);pos+=4;std::memcpy(csd->m.value+pos,bytes.data()+r.first,r.second-r.first);pos+=r.second-r.first;}
 return pos==n;
}
class Component;
thread_local Component* onWorker=nullptr;
class Component final:public C2Component,public std::enable_shared_from_this<Component> {
public:
 Component(Proof p,std::shared_ptr<C2ComponentInterface> intf):p_(p),intf_(std::move(intf)){}
 ~Component() override{
  // Last reference may be the worker capture after its own bounded teardown.
  if(onWorker==this){if(worker_.joinable())worker_.detach();}
  else (void)release();
 }
 std::shared_ptr<C2ComponentInterface> intf() override{return intf_;}
 c2_status_t setListener_vb(const std::shared_ptr<Listener>& l,c2_blocking_t block) override {
  std::unique_lock<std::mutex> lock(mu_,std::defer_lock);
  if(block==C2_DONT_BLOCK){if(!lock.try_lock())return C2_BLOCKING;}else lock.lock();
  if(released_||(running_&&l))return C2_BAD_STATE;
  if(callback_){if(block==C2_DONT_BLOCK||onWorker==this)return C2_BLOCKING;cv_.wait(lock,[this]{return !callback_;});}
  listener_=l;return C2_OK;
 }
 c2_status_t start() override{
  if(onWorker==this)return C2_BAD_STATE;
  std::lock_guard<std::mutex> life(lifecycle_);
  std::unique_lock<std::mutex> lock(mu_);
  if(released_||running_||worker_.joinable()||!listener_||failed_)return C2_BAD_STATE;
  node_=authorizedNode(p_);if(node_.empty())return C2_NOT_FOUND;
  terminate_=false;started_=false;initOk_=false;running_=true;drain_=false;eosQueued_=false;flushRequested_=false;flushing_=false;cleanupOk_=true;
  auto self=shared_from_this();worker_=std::thread([self]{onWorker=self.get();self->run();});
  if(!cv_.wait_for(lock,std::chrono::seconds(3),[this]{return started_;})){terminate_=true;cv_.notify_all();return C2_TIMED_OUT;}
  return initOk_?C2_OK:C2_CORRUPTED;
 }
 c2_status_t queue_nb(std::list<std::unique_ptr<C2Work>>* const items) override{
  if(!items)return C2_BAD_VALUE;
  std::lock_guard<std::mutex> lock(mu_);
  if(!running_||terminate_||failed_||flushing_||eosQueued_||drain_)return C2_BAD_STATE;
  if(items->size()+pending_.size()+inFlight_>32)return C2_BLOCKING;
  bool eos=false;
  for(const auto& w:*items){
   if(!w||w->worklets.size()!=1||!w->worklets.front()||w->workletsProcessed||eos||
      (w->input.flags&~C2FrameData::FLAG_END_OF_STREAM)||!w->input.configUpdate.empty()||
      !w->worklets.front()->tunings.empty())return C2_BAD_VALUE;
   eos=bool(w->input.flags&C2FrameData::FLAG_END_OF_STREAM);
   if(w->input.buffers.empty()){if(!eos)return C2_BAD_VALUE;}
   else if(w->input.buffers.size()!=1||!w->input.buffers.front()||
           w->input.buffers.front()->data().graphicBlocks().size()!=1)return C2_BAD_VALUE;
  }
  eosQueued_=eos;pending_.splice(pending_.end(),*items);cv_.notify_all();return C2_OK;
 }
 c2_status_t announce_nb(const std::vector<C2WorkOutline>&) override{return C2_OMITTED;}
 c2_status_t drain_nb(drain_mode_t) override {
  // Explicit EOS work is supported. Do not report synthetic EOS for a drain
  // racing the final already-completed work. General drain remains unqualified.
  return C2_OMITTED;
 }
 c2_status_t flush_sm(flush_mode_t mode,std::list<std::unique_ptr<C2Work>>* const flushed) override{
  if(!flushed||mode!=FLUSH_COMPONENT)return C2_BAD_VALUE;
  std::lock_guard<std::mutex> lock(mu_);
  if(!running_||terminate_||failed_||flushing_)return C2_BAD_STATE;
  for(auto& w:pending_){w->result=C2_NOT_FOUND;w->workletsProcessed=0;}
  flushed->splice(flushed->end(),pending_);flushRequested_=flushing_=true;cv_.notify_all();return C2_OK;
 }
 c2_status_t stop() override{
  if(onWorker==this)return C2_BAD_STATE; // never wait for own callback
  std::lock_guard<std::mutex> life(lifecycle_);return stopLocked();
 }
 c2_status_t reset() override{return stop();}
 c2_status_t release() override{
  if(onWorker==this)return C2_BAD_STATE;
  std::lock_guard<std::mutex> life(lifecycle_);auto r=stopLocked();
  std::lock_guard<std::mutex> l(mu_);released_=true;listener_.reset();return r;
 }
private:
 c2_status_t stopLocked(){
  {std::lock_guard<std::mutex> l(mu_);terminate_=true;cv_.notify_all();}
  if(worker_.joinable())worker_.join();
  std::lock_guard<std::mutex> l(mu_);running_=false;return cleanupOk_?C2_OK:C2_CORRUPTED;
 }
 struct Work {std::unique_ptr<C2Work> w;bool ebd=false,fbd=false,eos=false,empty=false;uint64_t idx=0;int64_t pts=0;};
 void notify(std::list<std::unique_ptr<C2Work>> items,bool error=false){
  std::shared_ptr<Listener> l;
  {std::lock_guard<std::mutex> lock(mu_);l=listener_;callback_=bool(l);}
  if(l){std::weak_ptr<C2Component> self=weak_from_this();if(!items.empty())l->onWorkDone_nb(self,std::move(items));if(error)l->onError_nb(self,C2_CORRUPTED);}
  {std::lock_guard<std::mutex> lock(mu_);callback_=false;cv_.notify_all();}
 }
 static void mark(Work& w,c2_status_t status,bool eos){
  w.w->result=status;w.w->workletsProcessed=status==C2_OK?1:0;
  for(auto& b:w.w->input.buffers)b.reset();
  auto& out=w.w->worklets.front()->output;out.ordinal=w.w->input.ordinal;
  if(status!=C2_OK){out.buffers.clear();out.configUpdate.clear();}
  out.flags=eos?C2FrameData::FLAG_END_OF_STREAM:static_cast<C2FrameData::flags_t>(0);
 }
 void failAll(std::deque<Work>& active,c2_status_t status,bool error){
  std::list<std::unique_ptr<C2Work>> done;
  for(auto& w:active){mark(w,status,false);done.push_back(std::move(w.w));}
  active.clear();
  {
   std::lock_guard<std::mutex> lock(mu_);
   for(auto& w:pending_){w->result=status;w->workletsProcessed=0;for(auto& b:w->input.buffers)b.reset();}
   done.splice(done.end(),pending_);inFlight_=0;
   if(error)failed_=true;
  }
  notify(std::move(done),error);
 }
 c2_status_t allocPool(){return GetCodec2BlockPool(C2BlockPool::BASIC_LINEAR,shared_from_this(),&pool_);}
 void run(){
  Bridge dev;std::deque<Work> active;
  bool ok=allocPool()==C2_OK&&pool_&&authorizedNode(p_)==node_&&dev.openExact(node_,p_.geometry);
  {
   std::lock_guard<std::mutex> l(mu_);started_=true;initOk_=ok;cv_.notify_all();
  }
  bool eosSent=false,eosSeen=false,csdDone=false,drainComplete=false;
  int64_t lastPts=-1;
  auto progress=std::chrono::steady_clock::now();
  while(ok){
   bool stop=false,flush=false,drain=false;
   {
    std::unique_lock<std::mutex> l(mu_);stop=terminate_;flush=flushRequested_;drain=drain_;
    if(!stop&&!flush&&pending_.empty()&&active.empty()&&!drain&& !eosSent){cv_.wait_for(l,std::chrono::milliseconds(10));}
    if(flush)flushRequested_=false;
   }
   if(stop||weak_from_this().use_count()==1)break;
   if(authorizedNode(p_)!=node_){ok=false;break;}
   if(flush){
    const bool clean=dev.close();failAll(active,C2_NOT_FOUND,false);
    ok=clean&&dev.openExact(node_,p_.geometry);
    eosSent=eosSeen=csdDone=drainComplete=false;lastPts=-1;
    {std::lock_guard<std::mutex> l(mu_);flushing_=false;drain_=eosQueued_=false;cv_.notify_all();}
    continue;
   }
   if(drainComplete){std::this_thread::sleep_for(std::chrono::milliseconds(10));continue;}
   while(!eosSent&&dev.available()){
    std::unique_ptr<C2Work> w;
    {std::lock_guard<std::mutex> l(mu_);if(pending_.empty())break;w=std::move(pending_.front());pending_.pop_front();++inFlight_;}
    Work next;next.idx=w->input.ordinal.frameIndex.peeku();next.pts=w->input.ordinal.timestamp.peeku();
    next.eos=bool(w->input.flags&C2FrameData::FLAG_END_OF_STREAM);next.empty=w->input.buffers.empty();next.w=std::move(w);
    if(next.pts<0||(!next.empty&&next.pts<=lastPts)||std::any_of(active.begin(),active.end(),[&](const Work& a){return a.idx==next.idx||(!a.empty&&!next.empty&&a.pts==next.pts);})){active.push_back(std::move(next));ok=false;break;}
    if(next.empty){next.ebd=next.fbd=true;}
    else{
     auto b=next.w->input.buffers.front()->data().graphicBlocks();
     if(b.size()!=1||!dev.queue(b.front(),next.idx,next.pts)){active.push_back(std::move(next));ok=false;break;}
     lastPts=next.pts;
    }
    const bool end=next.eos;active.push_back(std::move(next));progress=std::chrono::steady_clock::now();
    if(end)break;
   }
   if(!ok)break;
   bool wantEos=drain||(!active.empty()&&active.back().eos);
   if(wantEos&&!eosSent&&dev.available()){
    if(drain&&!active.empty())active.back().eos=true;
    if(!dev.queueEos()){ok=false;break;}
    eosSent=true;progress=std::chrono::steady_clock::now();
   }
   bool valid=true;
   ok=dev.pump([&](uint64_t idx){
      auto it=std::find_if(active.begin(),active.end(),[&](const Work& a){return a.idx==idx&&!a.empty;});
      if(it==active.end()||it->ebd){valid=false;return;}it->ebd=true;for(auto& b:it->w->input.buffers)b.reset();progress=std::chrono::steady_clock::now();
    },[&](Output&& o){
      progress=std::chrono::steady_clock::now();
      if(o.eos){if(!eosSent||eosSeen)return false;eosSeen=true;}
      if(!o.hasFrame)return o.eos;
      auto it=std::find_if(active.begin(),active.end(),[&](const Work& a){return !a.empty&&a.pts==o.pts;});
      if(it==active.end()||it->fbd||o.bytes.empty())return false;
      auto& out=it->w->worklets.front()->output;
      if(!csdDone){if(!o.key)return false;std::unique_ptr<C2StreamInitDataInfo::output> csd;if(!makeCsd(o.bytes,p_.geometry.fourcc==V4L2_PIX_FMT_HEVC,csd))return false;out.configUpdate.push_back(std::move(csd));csdDone=true;}
      std::shared_ptr<C2LinearBlock> block;
      if(pool_->fetchLinearBlock(o.bytes.size(),C2MemoryUsage(C2MemoryUsage::CPU_READ|C2MemoryUsage::CPU_WRITE),&block)!=C2_OK||!block)return false;
      {auto map=block->map();if(map.wait(1000000000LL)!=C2_OK)return false;auto v=map.get();if(v.error()!=C2_OK||!v.data()||v.size()<o.bytes.size())return false;std::memcpy(v.data(),o.bytes.data(),o.bytes.size());}
      auto b=C2Buffer::CreateLinearBuffer(block->share(block->offset(),o.bytes.size(),C2Fence()));if(!b)return false;
      if(o.key)b->setInfo(std::make_shared<C2StreamPictureTypeMaskInfo::output>(0u,C2Config::SYNC_FRAME));
      out.buffers.push_back(std::move(b));it->fbd=true;return true;
    })&&valid;
   if(!ok)break;
   if(eosSent&&eosSeen&&dev.drained()){
    if(!std::all_of(active.begin(),active.end(),[](const Work& w){return w.ebd&&w.fbd;})){ok=false;break;}
    // Do not report EOS success before actual driver teardown succeeds.
    if(!dev.close()){ok=false;break;}drainComplete=true;
   }
   std::list<std::unique_ptr<C2Work>> done;
   while(!active.empty()&&active.front().ebd&&active.front().fbd&&(!active.front().eos||drainComplete)){
    auto& w=active.front();mark(w,C2_OK,w.eos);done.push_back(std::move(w.w));active.pop_front();
   }
   if(!done.empty()){std::lock_guard<std::mutex> l(mu_);inFlight_-=done.size();}
   if(!done.empty())notify(std::move(done));
   if((!active.empty()||(eosSent&&!drainComplete))&&std::chrono::steady_clock::now()-progress>std::chrono::seconds(20)){ok=false;break;}
   std::this_thread::sleep_for(std::chrono::milliseconds(5));
  }
  bool clean=dev.close();failAll(active,ok&&clean?C2_NOT_FOUND:C2_CORRUPTED,!ok||!clean);
  {std::lock_guard<std::mutex> l(mu_);cleanupOk_=clean;running_=false;cv_.notify_all();}
  pool_.reset();
 }
 Proof p_;
 std::shared_ptr<C2ComponentInterface> intf_;
 std::shared_ptr<C2BlockPool> pool_;
 std::mutex lifecycle_,mu_;std::condition_variable cv_;std::shared_ptr<Listener> listener_;std::thread worker_;
 std::string node_;std::list<std::unique_ptr<C2Work>> pending_;size_t inFlight_=0;
 bool released_=false,running_=false,terminate_=false,started_=false,initOk_=false,failed_=false,
  callback_=false,drain_=false,eosQueued_=false,flushRequested_=false,flushing_=false,cleanupOk_=true;
};
class Factory final:public C2ComponentFactory{
public:
 Factory(Proof p,std::shared_ptr<C2ReflectorHelper> r):p_(p),r_(std::move(r)){}
 c2_status_t createInterface(c2_node_id_t id,std::shared_ptr<C2ComponentInterface>*const out,InterfaceDeleter d)override{
  if(!out||!r_||!validProof(p_))return C2_BAD_VALUE;
  auto impl=std::make_shared<FixedInterface>(r_,p_);
  *out=std::shared_ptr<C2ComponentInterface>(new SimpleInterface<FixedInterface>(p_.name,id,impl),d);return *out?C2_OK:C2_NO_MEMORY;
 }
 c2_status_t createComponent(c2_node_id_t id,std::shared_ptr<C2Component>*const out,ComponentDeleter deleter)override{
  if(!out)return C2_BAD_VALUE;out->reset();if(authorizedNode(p_).empty())return C2_NOT_FOUND;
  std::shared_ptr<C2ComponentInterface> intf;auto rc=createInterface(id,&intf,std::default_delete<C2ComponentInterface>());if(rc!=C2_OK)return rc;
  *out=std::shared_ptr<C2Component>(new Component(p_,std::move(intf)),deleter);return *out?C2_OK:C2_NO_MEMORY;
 }
private:Proof p_;std::shared_ptr<C2ReflectorHelper> r_;
};
}
std::vector<std::string> approvedNativeEncoderNames(){
 std::vector<std::string> names;std::set<std::string> unique;
 for(const auto& p:approvedNativeProofs())if(validProof(p)){if(!unique.insert(p.name).second)return {};names.emplace_back(p.name);}
 return names;
}
std::vector<std::string> approvedPublicEncoderNames(){
 std::vector<std::string> names;std::set<std::string> unique;
 for(const auto& p:approvedNativeProofs())if(validProof(p)&&hash64(p.ordinaryAppReceiptSha256)){if(!unique.insert(p.name).second)return {};names.emplace_back(p.name);}
 return names;
}
std::unique_ptr<C2ComponentFactory> createQualificationEncoderFactory(const std::string&name,std::shared_ptr<C2ReflectorHelper> r){
 const auto* p=findProof(name);if(!p||!r)return nullptr;
 return std::make_unique<Factory>(*p,std::move(r));
}
std::unique_ptr<C2ComponentFactory> createEncoderFactory(const std::string&name,std::shared_ptr<C2ReflectorHelper> r){
 const auto* p=findProof(name);if(!p||!hash64(p->ordinaryAppReceiptSha256)||!r)return nullptr;
 return std::make_unique<Factory>(*p,std::move(r));
}
}
