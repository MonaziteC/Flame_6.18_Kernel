// SPDX-License-Identifier: BSD-3-Clause
// Real in-process C2Component test. No global component-store registration,
// Codec2 service, MediaCodec fallback, Android manifest or SELinux changes.
#include "FlameC2LocalGate.h"
#include "fixture_expected.h"
#include <C2Buffer.h>
#include <C2Component.h>
#include <C2Config.h>
#include <C2PlatformSupport.h>
#include <C2Work.h>
#include <v4l2_codec2/v4l2/V4L2ComponentStore.h>
#include <array>
#include <atomic>
#include <exception>
#include <chrono>
#include <condition_variable>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <list>
#include <memory>
#include <mutex>
#include <vector>
#include <fcntl.h>
#include <signal.h>
#include <sys/stat.h>
#include <unistd.h>
#include <errno.h>
#include <inttypes.h>

namespace {
constexpr char kComponent[] = "c2.flame.venus.avc.decoder";
constexpr uint64_t kCsdIndex=1, kFirstFrameIndex=2, kEosIndex=kFirstFrameIndex+FIX_N;
constexpr unsigned kWorks=FIX_N+2;
constexpr int64_t kFenceNs=1000000000LL;
volatile sig_atomic_t stopped=0;
std::atomic<const char*> phase{"startup"};
void terminateDiagnostic(){
    // Real unexpected C++ termination remains fatal, never translated to a pass.
    std::fprintf(stderr,"C2_TERMINATE phase=%s\n",phase.load(std::memory_order_relaxed));
    std::fflush(stderr);std::abort();
}
void term(int){stopped=1;}
void hardTimeout(int){const char msg[]="RESULT status=HARD_TIMEOUT code=124 local_c2_release_unverified=1\n"; (void)write(STDERR_FILENO,msg,sizeof(msg)-1);_exit(124);}
uint64_t pts(unsigned frame){return UINT64_C(1000000)+frame*(1000000/FIX_FPS);}
uint64_t fnv(const uint8_t*p,size_t n){uint64_t v=UINT64_C(14695981039346656037);while(n--)v=(v^*p++)*UINT64_C(1099511628211);return v;}
using Bytes=std::vector<uint8_t>;
using WorkList=std::list<std::unique_ptr<C2Work>>;
struct Input {Bytes csd;std::array<Bytes,FIX_N> frames;};
struct Nal {size_t start,header,end;unsigned type;};

bool fixture(const char* path,Input* input){
    if(!input)return false;
    int fd=open(path,O_RDONLY|O_CLOEXEC|O_NOFOLLOW);
    if(fd<0)return false;
    struct stat sb{};Bytes b(FIX_SIZE);size_t got=0;
    bool ok=fstat(fd,&sb)==0&&S_ISREG(sb.st_mode)&&sb.st_size==FIX_SIZE;
    while(ok&&got<b.size()){
        auto r=read(fd,b.data()+got,b.size()-got);
        if(r<0&&errno==EINTR&&!stopped)continue;
        if(r<=0){ok=false;break;}got+=static_cast<size_t>(r);
    }
    if(close(fd))ok=false;
    if(!ok||got!=b.size()||fnv(b.data(),b.size())!=FIX_FNV)return false;
    std::vector<Nal> nals;
    for(size_t i=0;i+3<=b.size();){
        size_t h=0;
        if(i+4<=b.size()&&!b[i]&&!b[i+1]&&!b[i+2]&&b[i+3]==1)h=4;
        else if(!b[i]&&!b[i+1]&&b[i+2]==1)h=3;
        if(!h){++i;continue;}
        if(i+h>=b.size())return false;
        if(!nals.empty())nals.back().end=i;
        nals.push_back({i,i+h,b.size(),unsigned(b[i+h]&31)});i+=h+1;
    }
    unsigned sps=0,pps=0;size_t end=0,nalIndex=0;
    for(unsigned i=0;i<FIX_N;i++){
        const auto off=fixture_aus[i].offset,len=fixture_aus[i].size;
        if(off!=end||off>b.size()||len>b.size()-off||!len)return false;
        end=off+len;unsigned vcl=0,aud=0;
        while(nalIndex<nals.size()&&nals[nalIndex].start<end){
            auto n=nals[nalIndex++];
            if(n.start<off||n.header>=n.end||n.end>end)return false;
            if(n.type==9){if(n.start!=off)return false;aud++;}
            if(n.type==7||n.type==8){
                if(i!=0||vcl)return false;
                if(n.type==7){if(sps||pps)return false;sps++;}
                else{if(sps!=1||pps)return false;pps++;}
                input->csd.insert(input->csd.end(),b.begin()+n.start,b.begin()+n.end);
            }else{
                if(n.type==1||n.type==5){if(n.type!=(i?1U:5U))return false;vcl++;}
                input->frames[i].insert(input->frames[i].end(),b.begin()+n.start,b.begin()+n.end);
            }
        }
        if(aud!=1||vcl!=1||input->frames[i].empty())return false;
    }
    if(end!=b.size()||nalIndex!=nals.size()||sps!=1||pps!=1||input->csd.empty())return false;
    size_t bytes=input->csd.size();for(const auto& f:input->frames)bytes+=f.size();
    return bytes==b.size();
}

std::shared_ptr<C2Buffer> linear(const std::shared_ptr<C2BlockPool>& pool,const Bytes& bytes){
    if(!pool||bytes.empty()||bytes.size()>FIX_SIZE)return nullptr;
    std::shared_ptr<C2LinearBlock> block;
    const C2MemoryUsage usage(C2MemoryUsage::CPU_READ,C2MemoryUsage::CPU_WRITE);
    c2_status_t ret=pool->fetchLinearBlock(static_cast<uint32_t>(bytes.size()),usage,&block);
    if(ret!=C2_OK||!block){printf("INPUT_ALLOC rc=%d\n",int(ret));return nullptr;}
    {
        auto acquired=block->map();
        if(acquired.wait(kFenceNs)!=C2_OK)return nullptr;
        auto view=acquired.get();
        if(view.error()!=C2_OK||view.capacity()<bytes.size()||!view.data())return nullptr;
        memcpy(view.data(),bytes.data(),bytes.size());
    }
    return C2Buffer::CreateLinearBuffer(block->share(0,static_cast<uint32_t>(bytes.size()),C2Fence()));
}
std::unique_ptr<C2Work> work(const std::shared_ptr<C2BlockPool>& pool,const Bytes* bytes,uint64_t index,uint64_t stamp,C2FrameData::flags_t flags){
    auto w=std::make_unique<C2Work>();
    w->input.flags=flags;w->input.ordinal.frameIndex=index;w->input.ordinal.timestamp=stamp;w->input.ordinal.customOrdinal=index;
    w->workletsProcessed=0;w->result=C2_OK;
    if(bytes){auto b=linear(pool,*bytes);if(!b)return nullptr;w->input.buffers.push_back(std::move(b));}
    w->worklets.emplace_back(std::make_unique<C2Worklet>());
    w->worklets.front()->component=0; // no tunnel; the one local component
    return w;
}

// Only enqueue returned ownership here. Mapping/validation occurs on main,
// outside the component's decoder callback/lock/sequence.
class Listener final : public C2Component::Listener {
public:
    explicit Listener(const std::shared_ptr<C2Component>& c): expected_(c){}
    void onWorkDone_nb(std::weak_ptr<C2Component> c,WorkList items) override {
        std::lock_guard<std::mutex> lock(mu_);
        ++batches_;
        const bool valid=same(c)&&!items.empty()&&received_+items.size()<=kWorks&&!sealed_;
        printf("CALLBACK work_batch=%u count=%zu total_before=%zu component_match=%u sealed=%u\n",batches_,items.size(),received_,unsigned(same(c)),unsigned(sealed_));
        if(!valid){error_=true;++invalidBatches_;}
        else{
            received_+=items.size();
            for(const auto& w:items){
                if(!w){error_=true;++invalidBatches_;continue;}
                if(w->result!=C2_OK)++failedWorks_;
                printf("CALLBACK work index=%" PRIu64 " rc=%d processed=%u input_buffers=%zu worklets=%zu\n",
                       uint64_t(w->input.ordinal.frameIndex.peekull()),int(w->result),w->workletsProcessed,w->input.buffers.size(),w->worklets.size());
            }
            done_.splice(done_.end(),items);
        }
        cv_.notify_all();
    }
    void onTripped_nb(std::weak_ptr<C2Component> c,std::vector<std::shared_ptr<C2SettingResult>> r) override {
        std::lock_guard<std::mutex> lock(mu_);error_=true;++tripped_;
        printf("CALLBACK tripped settings=%zu component_match=%u\n",r.size(),unsigned(same(c)));cv_.notify_all();
    }
    void onError_nb(std::weak_ptr<C2Component> c,uint32_t code) override {
        std::lock_guard<std::mutex> lock(mu_);error_=true;++errors_;lastError_=code;
        printf("CALLBACK error code=%u component_match=%u callback_count=%zu\n",code,unsigned(same(c)),received_);cv_.notify_all();
    }
    bool next(WorkList* out,std::chrono::steady_clock::time_point deadline){
        std::unique_lock<std::mutex> lock(mu_);
        while(done_.empty()&&!error_&&!stopped&&std::chrono::steady_clock::now()<deadline){
            cv_.wait_for(lock,std::chrono::milliseconds(100));
        }
        if(error_||stopped||done_.empty()){
            printf("C2_CALLBACK_WAIT_END error=%u stopped=%u pending=%zu received=%zu deadline=%u\n",
                   unsigned(error_),unsigned(bool(stopped)),done_.size(),received_,unsigned(std::chrono::steady_clock::now()>=deadline));return false;
        }
        out->splice(out->end(),done_);return true;
    }
    bool complete(){std::lock_guard<std::mutex> lock(mu_);return !error_&&!failedWorks_&&done_.empty()&&received_==kWorks;}
    void seal(){std::lock_guard<std::mutex> lock(mu_);sealed_=true;}
    void summarize(){std::lock_guard<std::mutex> lock(mu_);
        printf("C2_CALLBACK_SUMMARY received=%zu batches=%u failed_works=%u errors=%u last_error=%u tripped=%u invalid_batches=%u pending=%zu sealed=%u\n",
               received_,batches_,failedWorks_,errors_,lastError_,tripped_,invalidBatches_,done_.size(),unsigned(sealed_));}
    void clear(){std::lock_guard<std::mutex> lock(mu_);done_.clear();}
private:
    bool same(const std::weak_ptr<C2Component>& c)const{auto a=c.lock();auto b=expected_.lock();return a&&b&&a.get()==b.get();}
    std::weak_ptr<C2Component> expected_;
    std::mutex mu_;std::condition_variable cv_;WorkList done_;size_t received_=0;
    unsigned batches_=0,failedWorks_=0,errors_=0,lastError_=0,tripped_=0,invalidBatches_=0;
    bool error_=false,sealed_=false;
};

bool planeValid(const C2PlaneInfo& p,uint32_t scale,uint32_t w,uint32_t h){
    if(p.colSampling!=scale||p.rowSampling!=scale||p.allocatedDepth!=8||p.bitDepth!=8||p.rightShift!=0||
       p.colInc<1||p.colInc>2||p.rowInc<1||!w||!h||w>8192||h>8192)return false;
    const uint64_t cols=(w+scale-1)/scale,rows=(h+scale-1)/scale;
    const uint64_t lastCol=(cols-1)*static_cast<uint64_t>(p.colInc);
    const uint64_t span=(rows-1)*static_cast<uint64_t>(p.rowInc)+lastCol+1;
    return lastCol<static_cast<uint64_t>(p.rowInc)&&span<=64ULL*1024*1024&&
        p.minOffset(static_cast<uint32_t>(cols),static_cast<uint32_t>(rows))==0&&
        p.maxOffset(static_cast<uint32_t>(cols),static_cast<uint32_t>(rows))==static_cast<ssize_t>(span);
}
unsigned mean(const uint8_t* base,const C2PlaneInfo& p,unsigned x,unsigned y){
    unsigned sum=0;
    for(unsigned j=y-4;j<y+4;j++)for(unsigned i=x-4;i<x+4;i++)
        sum+=base[static_cast<size_t>(j)*static_cast<size_t>(p.rowInc)+static_cast<size_t>(i)*static_cast<size_t>(p.colInc)];
    return (sum+32)/64;
}
bool graphic(const std::shared_ptr<C2Buffer>& b,unsigned frame){
    if(!b||frame>=FIX_N||b->data().type()!=C2BufferData::GRAPHIC)return false;
    auto blocks=b->data().graphicBlocks();if(blocks.size()!=1)return false;
    const auto crop=blocks[0].crop();
    if(crop.left||crop.top||crop.width!=FIX_W||crop.height!=FIX_H)return false;
    auto mapped=blocks[0].map();if(mapped.wait(kFenceNs)!=C2_OK)return false;
    const auto view=mapped.get();const auto vc=view.crop();
    if(view.error()!=C2_OK||vc.left||vc.top||vc.width<FIX_W||vc.height<FIX_H||
       view.width()<FIX_W||view.height()<FIX_H||view.width()>8192||view.height()>8192)return false;
    const auto layout=view.layout();auto data=view.data();
    if(layout.type!=C2PlanarLayout::TYPE_YUV||layout.numPlanes!=3||!data)return false;
    int yi=-1,ui=-1,vi=-1;
    for(unsigned p=0;p<3;p++){
        if(!data[p])return false;
        switch(layout.planes[p].channel){
        case C2PlaneInfo::CHANNEL_Y: if(yi>=0)return false;yi=p;break;
        case C2PlaneInfo::CHANNEL_CB: if(ui>=0)return false;ui=p;break;
        case C2PlaneInfo::CHANNEL_CR: if(vi>=0)return false;vi=p;break;
        default:return false;
        }
    }
    if(yi<0||ui<0||vi<0||data[ui]==data[vi]||data[yi]==data[ui]||data[yi]==data[vi])return false;
    const auto& yp=layout.planes[yi];const auto& up=layout.planes[ui];const auto& vp=layout.planes[vi];
    if(!planeValid(yp,1,FIX_W,FIX_H)||!planeValid(up,2,FIX_W,FIX_H)||!planeValid(vp,2,FIX_W,FIX_H)||yp.colInc!=1)return false;
    unsigned y[4]={mean(data[yi],yp,FIX_W/4,FIX_H/4),mean(data[yi],yp,3*FIX_W/4,FIX_H/4),
                   mean(data[yi],yp,FIX_W/4,3*FIX_H/4),mean(data[yi],yp,3*FIX_W/4,3*FIX_H/4)};
    // The fixture's independent full YUV software reference exactly matches
    // these generated uniform U/V planes. Only actual mapped output is sampled.
    const unsigned u=mean(data[ui],up,FIX_W/4,FIX_H/4),v=mean(data[vi],vp,FIX_W/4,FIX_H/4);
    const unsigned eu=90+(frame*3)%60,ev=145+(frame*5)%60;
    bool ok=abs(int(u)-int(eu))<=6&&abs(int(v)-int(ev))<=6;
    for(unsigned i=0;i<4;i++)ok=ok&&abs(int(y[i])-int(fixture_aus[frame].y[i]))<=6;
    printf("C2_PIXELS frame=%u Y=%u,%u,%u,%u U=%u V=%u expected=%u,%u,%u,%u,%u,%u row=%d,%d,%d col=%d,%d,%d content=%s\n",frame,y[0],y[1],y[2],y[3],u,v,fixture_aus[frame].y[0],fixture_aus[frame].y[1],fixture_aus[frame].y[2],fixture_aus[frame].y[3],eu,ev,yp.rowInc,up.rowInc,vp.rowInc,yp.colInc,up.colInc,vp.colInc,ok?"match":"BAD");
    return ok;
}
struct Results {
    std::array<bool,kWorks+1> seen{};unsigned queued=0,returned=0,frames=0,matched=0,ptsMatched=0,csd=0,eos=0;
    bool consume(const C2Work& w){
        const auto index=w.input.ordinal.frameIndex.peekull();
        auto reject=[&](const char* reason){printf("C2_WORK_REJECT reason=%s index=%" PRIu64 " rc=%d processed=%u input_flags=0x%x worklets=%zu\n",reason,uint64_t(index),int(w.result),w.workletsProcessed,unsigned(w.input.flags),w.worklets.size());return false;};
        if(index<kCsdIndex||index>kEosIndex||seen[index]||w.result!=C2_OK||w.workletsProcessed!=1||w.worklets.size()!=1||!w.worklets.front())return reject("ordinal_status_worklet");
        for(const auto& b:w.input.buffers)if(b)return reject("input_ownership");
        const auto& out=w.worklets.front()->output;const auto ostamp=out.ordinal.timestamp.peekull();
        const uint64_t expected=index==kCsdIndex?0:(index==kEosIndex?pts(FIX_N):pts(static_cast<unsigned>(index-kFirstFrameIndex)));
        if(out.ordinal.frameIndex.peekull()!=index||w.input.ordinal.timestamp.peekull()!=expected||ostamp!=expected){
            printf("C2_ORDINAL_MISMATCH in=%" PRIu64 " out=%" PRIu64 " expected_pts=%" PRIu64 " actual_in=%" PRIu64 " actual_out=%" PRIu64 "\n",uint64_t(index),uint64_t(out.ordinal.frameIndex.peekull()),expected,uint64_t(w.input.ordinal.timestamp.peekull()),uint64_t(ostamp));return reject("ordinal_timestamp");}
        if(index==kCsdIndex){if(w.input.flags!=C2FrameData::FLAG_CODEC_CONFIG||!out.buffers.empty()||out.flags!=0)return reject("csd_contract");csd++;}
        else if(index==kEosIndex){if(w.input.flags!=C2FrameData::FLAG_END_OF_STREAM||!out.buffers.empty()||out.flags!=C2FrameData::FLAG_END_OF_STREAM||frames!=FIX_N||csd!=1)return reject("eos_contract");eos++;}
        else{
            unsigned frame=static_cast<unsigned>(index-kFirstFrameIndex);
            if(frame!=frames||w.input.flags!=0||out.flags!=0||out.buffers.size()!=1)return reject("frame_contract");
            frames++;ptsMatched++;
            if(!graphic(out.buffers.front(),frame))return reject("graphic_content_or_mapping");
            matched++;printf("C2_FRAME n=%u index=%" PRIu64 " pts_us=%" PRIu64 " content=match timestamp=match\n",frame,uint64_t(index),uint64_t(ostamp));
        }
        seen[index]=true;returned++;return true;
    }
    bool pass()const{return queued==kWorks&&returned==kWorks&&frames==FIX_N&&matched==FIX_N&&ptsMatched==FIX_N&&csd==1&&eos==1;}
};

bool verifyInterface(const std::shared_ptr<C2Component>& c){
    auto intf=c->intf();if(!intf||intf->getName()!=kComponent)return false;
    C2StreamPictureSizeInfo::output size(0u,0u,0u);
    C2StreamProfileLevelInfo::input pl(0u,C2Config::PROFILE_UNUSED,C2Config::LEVEL_UNUSED);
    std::vector<std::unique_ptr<C2Param>> heap;
    const auto r=intf->query_vb({&size,&pl},{},C2_MAY_BLOCK,&heap);
    printf("C2_INTERFACE name=%s rc=%d size=%ux%u profile=%u level=%u\n",intf->getName().c_str(),int(r),size.width,size.height,unsigned(pl.profile),unsigned(pl.level));
    return r==C2_OK&&size.width==FIX_W&&size.height==FIX_H&&
        pl.profile==C2Config::PROFILE_AVC_CONSTRAINED_BASELINE&&pl.level==C2Config::LEVEL_AVC_3;
}
} // namespace

int main(int argc,char**argv){
    setvbuf(stdout,nullptr,_IOLBF,0);
    std::set_terminate(terminateDiagnostic);
    if(argc!=8||strcmp(argv[1],"--reviewed-local")){fprintf(stderr,"usage: %s --reviewed-local fixture.h264 boot-id kernel-release /dev/videoN profile native-proof.txt\n",argv[0]);return 2;}
    struct sigaction sa{};sa.sa_handler=hardTimeout;sigemptyset(&sa.sa_mask);
    struct sigaction st{};st.sa_handler=term;sigemptyset(&st.sa_mask);
    if(sigaction(SIGALRM,&sa,nullptr)||sigaction(SIGTERM,&st,nullptr)||sigaction(SIGINT,&st,nullptr))return 3;
    sigset_t unblock;sigemptyset(&unblock);sigaddset(&unblock,SIGALRM);sigaddset(&unblock,SIGTERM);sigaddset(&unblock,SIGINT);
    if(sigprocmask(SIG_UNBLOCK,&unblock,nullptr))return 3;
    alarm(65);printf("C2_PROBE_PID=%ld\n",long(getpid()));
    Input in;Results results;
    if(!fixture(argv[2],&in)){puts("RESULT status=FAIL stage=fixture code=3");return 3;}
    // Gate validates exact prior native content+PTS+normal END, actual root,
    // live core/node/kernel/boot and independent per-boot one-shot marker.
    // No kVerified constant is set true in this program.
    if(!flameC2AcceptNativeProof(argv[3],argv[4],argv[5],argv[6],argv[7])){puts("RESULT status=FAIL stage=native_evidence_gate code=4");return 4;}
    printf("C2_FIXTURE original=%u CSD=%zu AUs=%u local_only=1\n",FIX_SIZE,in.csd.size(),FIX_N);
    auto store=android::V4L2ComponentStore::Create();
    std::shared_ptr<C2Component> c;std::shared_ptr<Listener> listener;std::shared_ptr<C2BlockPool> inputPool;
    const char* stage="local_store";bool ok=false,started=false,stopOk=false,releaseOk=false,postOk=false,detachOk=false;
    auto at=[&](const char* name){stage=name;phase.store(name,std::memory_order_relaxed);};
    at(stage);
    do{
        if(!store||stopped)break;
        auto traits=store->listComponents();
        if(traits.size()!=1||!traits.front()||traits.front()->name!=kComponent||traits.front()->kind!=C2Component::KIND_DECODER)break;
        at("create_component");
        if(store->createComponent(kComponent,&c)!=C2_OK||!c||!verifyInterface(c))break;
        at("real_input_pool");
        if(android::GetCodec2BlockPool(C2BlockPool::BASIC_LINEAR,c,&inputPool)!=C2_OK||!inputPool)break;
        WorkList works;
        auto cw=work(inputPool,&in.csd,kCsdIndex,0,C2FrameData::FLAG_CODEC_CONFIG);if(!cw)break;works.push_back(std::move(cw));
        bool allocOk=true;
        for(unsigned i=0;i<FIX_N;i++){
            auto w=work(inputPool,&in.frames[i],kFirstFrameIndex+i,pts(i),static_cast<C2FrameData::flags_t>(0));
            if(!w){allocOk=false;break;}works.push_back(std::move(w));
        }
        if(!allocOk)break;
        auto ew=work(inputPool,nullptr,kEosIndex,pts(FIX_N),C2FrameData::FLAG_END_OF_STREAM);if(!ew)break;works.push_back(std::move(ew));
        if(works.size()!=kWorks)break;
        at("listener_start");listener=std::make_shared<Listener>(c);
        const auto listenRc=c->setListener_vb(listener,C2_DONT_BLOCK);printf("C2_SET_LISTENER rc=%d\n",int(listenRc));if(listenRc!=C2_OK)break;
        const auto sr=c->start();printf("C2_START rc=%d\n",int(sr));if(sr!=C2_OK)break;started=true;
        at("queue_real_works");
        auto qr=c->queue_nb(&works);results.queued=kWorks-works.size();
        printf("C2_QUEUE requested=%u accepted=%u rc=%d\n",kWorks,results.queued,int(qr));
        if(qr!=C2_OK||!works.empty())break;
        at("actual_c2_output");
        const auto deadline=std::chrono::steady_clock::now()+std::chrono::seconds(40);
        while(results.returned<kWorks&&!stopped){
            WorkList done;if(!listener->next(&done,deadline))break;
            bool valid=true;for(const auto& w:done)if(!w||!results.consume(*w)){valid=false;break;}
            if(!valid){puts("C2_WORK rejected invalid/duplicate/incomplete content or ordinal");break;}
        }
        if(results.pass()&&listener->complete()&&!stopped){ok=true;at("complete");}
    }while(false);
    if(c){
        phase.store("stop",std::memory_order_relaxed);
        if(started){auto r=c->stop();stopOk=r==C2_OK;printf("C2_STOP rc=%d\n",int(r));}
        else stopOk=false;
        // The stop operation must return/join its decoder work and may deliver
        // abandoned callbacks. Keep listener attached until that has completed.
        if(stopOk&&listener){
            const auto rc=c->setListener_vb(nullptr,C2_MAY_BLOCK);
            detachOk=rc==C2_OK;printf("C2_DETACH_LISTENER rc=%d\n",int(rc));
            if(detachOk)listener->seal();
        }
        phase.store("release",std::memory_order_relaxed);
        auto r=c->release();releaseOk=r==C2_OK;printf("C2_RELEASE rc=%d\n",int(r));
        phase.store("destroy_component",std::memory_order_relaxed);c.reset();
    }
    // Release allocations after component teardown. Any late callback/error
    // invalidates an otherwise complete result rather than being discarded.
    phase.store("destroy_listener_pool_store",std::memory_order_relaxed);
    if(listener){listener->summarize();if(ok&&(!detachOk||!listener->complete())){ok=false;stage="late_callback_or_detach";}listener->clear();listener.reset();}
    inputPool.reset();store.reset();
    postOk=flameC2PostReleaseReady(argv[3],argv[4],argv[5],argv[6]);
    if(ok&&!stopOk)stage="component_stop";
    else if(ok&&!releaseOk)stage="component_release";
    else if(ok&&!postOk)stage="post_release_ready";
    const bool pass=ok&&results.pass()&&stopOk&&releaseOk&&detachOk&&postOk&&!stopped;
    alarm(0);
    printf("RESULT status=%s code=%d stage=%s queued=%u returned=%u frames=%u matched=%u ts_matches=%u csd=%u eos=%u stop=%u release=%u hfi_ready=%u host_end_required=1\n",pass?"LOCAL_C2_OUTPUT_OK":"FAIL",pass?0:7,stage,results.queued,results.returned,results.frames,results.matched,results.ptsMatched,results.csd,results.eos,stopOk,releaseOk,postOk);
    // No artificial quick exit: the local-only factory no longer initializes
    // unused HIDL InputBufferManager's unjoined process-lifetime thread.
    // Any unexpected destruction abort remains an actual nonzero result.
    phase.store("main_return_static_exit",std::memory_order_relaxed);
    return pass?0:7;
}
