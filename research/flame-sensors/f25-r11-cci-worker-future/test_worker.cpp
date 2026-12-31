/* SPDX-License-Identifier: Apache-2.0
 * Synthetic host transport fixtures. Vendor CCI symbols are mocked here.
 * Separate ARM64 link proof resolves actual real vendor symbols.
 */
#include "worker.h"
#include "cci_abi.h"
#include "wire_adapter.h"
#include <algorithm>
#include <array>
#include <cassert>
#include <chrono>
#include <cstring>
#include <iostream>
#include <mutex>
#include <condition_variable>
#include <thread>
#include <vector>
#include <unistd.h>
#include <sys/wait.h>
using namespace flame::cci;
using namespace std::chrono_literals;
namespace {
using Bytes=std::vector<uint8_t>;
enum Mode {Good, WrongPeer, WrongCid, RawTransportFailure, EpochChange,
    LookupBlocked, InitBlocked, SendBlocked, ReleaseBlocked, ReleaseDelayed,
    RevokeDuringClose, InitFailed, ReleaseFailed, LookupFailed, LookupFailedLate, ForeignErrorClient, SameCountReplacedAndReturned};
std::mutex m;
std::condition_variable cv;
Mode mode;
bool entered=false,proceed=false,releaseFired=false,returnAllowed=false;
unsigned lookups=0,inits=0,sends=0,errorRegs=0,releases=0,reads=0;
Indication ind=nullptr;Response resp=nullptr;Error err=nullptr;Release rel=nullptr;
void* indCtx=nullptr;void* respCtx=nullptr;void* errorCtx=nullptr;void* relCtx=nullptr;
void* responseBuf=nullptr;unsigned responseCap=0;
const auto HANDLE=reinterpret_cast<Client>(uintptr_t(0x42));
const auto SERVICE=reinterpret_cast<Service>(uintptr_t(0x77));
const flame_suid WANTED{55,66};
const flame_ssc_snapshot EP={{AF_QIPCRTR,7,29},3,3,2,true,true,true,true};
void reset(Mode q){
    std::lock_guard g(m);
    mode=q;entered=proceed=releaseFired=returnAllowed=false;
    lookups=inits=sends=errorRegs=releases=reads=0;
    ind=nullptr;resp=nullptr;err=nullptr;rel=nullptr;
    indCtx=respCtx=errorCtx=relCtx=responseBuf=nullptr;responseCap=0;
}
void v(Bytes&b,uint64_t x){do{b.push_back((x&127)|(x>=128?128:0));x>>=7;}while(x);}
void u(Bytes&b,uint64_t x,unsigned n){for(unsigned i=0;i<n;i++)b.push_back((x>>(8*i))&255);}
void f64(Bytes&b,unsigned id,uint64_t x){v(b,(id<<3)|1);u(b,x,8);}
void f32(Bytes&b,unsigned id,uint32_t x){v(b,(id<<3)|5);u(b,x,4);}
void nested(Bytes&b,unsigned id,const Bytes&x){
    v(b,(id<<3)|2);v(b,x.size());b.insert(b.end(),x.begin(),x.end());
}
void tlv(Bytes&b,uint8_t id,const Bytes& x){
    b.push_back(id);u(b,x.size(),2);b.insert(b.end(),x.begin(),x.end());
}
Bytes ack(uint64_t cid){
    Bytes x,c;tlv(x,2,{0,0,0,0});u(c,cid,8);tlv(x,0x10,c);return x;
}
Bytes event(uint64_t cid,unsigned membership){
    Bytes x,q,outer,lookup,payload,e,uid,data;
    f64(lookup,1,UINT64_C(0xabababababababab));f64(lookup,2,UINT64_C(0xabababababababab));
    nested(payload,1,Bytes{'g','y','r','o'});
    if(membership){f64(uid,1,membership==1?WANTED.lo:WANTED.lo+1);f64(uid,2,WANTED.hi);nested(payload,2,uid);}
    f32(e,1,768);f64(e,2,25000);nested(e,3,payload);
    nested(outer,1,lookup);nested(outer,2,e);
    u(q,cid,8);tlv(x,1,q);
    u(data,outer.size(),2);data.insert(data.end(),outer.begin(),outer.end());tlv(x,2,data);
    return x;
}
void emitInd(uint64_t cid,unsigned membership){
    auto data=event(cid,membership);assert(ind);ind(HANDLE,0x21,data.data(),data.size(),indCtx);
}
void emitAck(uint64_t cid){
    auto data=ack(cid);assert(resp&&responseCap>=data.size());
    std::memcpy(responseBuf,data.data(),data.size());
    resp(HANDLE,0x20,responseBuf,data.size(),respCtx,0);
}
void block(){
    std::unique_lock lk(m);entered=true;cv.notify_all();
    cv.wait(lk,[]{return proceed;});
}
void waitEntered(){
    std::unique_lock lk(m);assert(cv.wait_for(lk,3s,[]{return entered;}));
}
void unblock(){
    std::lock_guard g(m);proceed=true;cv.notify_all();
}
int snapshot(void*,flame_ssc_snapshot *s,int64_t end){
    assert(monotonicMs()<end);*s=EP;
    if(++reads>=4&&mode==EpochChange){++s->physical_epoch;++s->listener_epoch;}
    return 0;
}
Query query(uint64_t id,int ms){
    Query q{};q.endpoint=EP;q.uid=WANTED;std::strcpy(q.datatype,"gyro");
    q.requestId=id;q.deadlineMs=monotonicMs()+ms;return q;
}
std::shared_ptr<Control> control(const Query&q){return std::make_shared<Control>(q.requestId,q.deadlineMs);}
void waitPhase(const Control&c,Phase p){
    auto end=monotonicMs()+3000;
    while(c.currentPhase()!=p&&monotonicMs()<end)std::this_thread::sleep_for(1ms);
    assert(c.currentPhase()==p);
}
void untilExpired(const Query&q,std::shared_ptr<Control> c){
    auto n=monotonicMs();
    if(n<=q.deadlineMs)std::this_thread::sleep_for(std::chrono::milliseconds(q.deadlineMs-n+10));
    auto t=monotonicMs();assert(poll(*c)==Outcome::Timeout&&monotonicMs()-t<40);
}
void busy(){
    auto q=query(999,1000);auto c=control(q);
    runMemberQuery(q,c,snapshot,nullptr);assert(poll(*c)==Outcome::Busy&&!laneReusable(*c));
}
}
namespace flame::cci {
extern "C" Service SNS_CLIENT_SVC_get_service_object_internal_v01(int32_t a,int32_t b,int32_t c){
    assert(a==1&&b==3&&c==6);return SERVICE;
}
extern "C" int qmi_client_get_service_list(Service s,ServiceInfo* list,unsigned *n,unsigned *total){
    assert(s==SERVICE&&*n==5);++lookups;
    if(mode==LookupBlocked||mode==LookupFailedLate)block();
    if(mode==LookupFailed||mode==LookupFailedLate){*n=*total=0;return -2;}
    *n=*total=1;
    uint8_t bytes[20]={3,1,0,0,0x90,1,0,0,1,0,0,0,7,0,0,0,29,0,0,0};
    if(mode==WrongPeer)bytes[16]++;
    std::memcpy(list[0].bytes,bytes,20);return 0;
}
extern "C" int qmi_client_init(ServiceInfo*list,Service s,Indication cb,void*ctx,void*osm,Client*out){
    assert(s==SERVICE&&list->bytes[0]==3&&list->bytes[16]==29&&osm==nullptr);
    ++inits;ind=cb;indCtx=ctx;
    if(mode==InitBlocked)block();
    if(mode==InitFailed){*out=nullptr;return -2;}
    *out=HANDLE;return 0;
}
extern "C" int qmi_client_register_error_cb(Client h,Error cb,void*ctx){
    assert(h==HANDLE);++errorRegs;err=cb;errorCtx=ctx;
    return 0;
}
extern "C" int qmi_client_send_raw_msg_async(Client h,unsigned msg,void*req,unsigned reqn,
           void*buf,unsigned n,Response cb,void*ctx,Transaction*out){
    assert(h==HANDLE&&msg==0x20&&n==65536&&reqn>5);
    auto*p=static_cast<const uint8_t*>(req);
    assert(p[0]==1&&unsigned(p[1]|p[2]<<8)==reqn-3&&unsigned(p[3]|p[4]<<8)==reqn-5);
    ++sends;resp=cb;respCtx=ctx;responseBuf=buf;responseCap=n;
    if(mode==SendBlocked)block();
    if(mode==ForeignErrorClient){err(reinterpret_cast<Client>(uintptr_t(0x99)),-16,errorCtx);}
    else if(mode==RawTransportFailure){resp(HANDLE,0x20,nullptr,0,respCtx,-16);}
    else {emitInd(44,1);emitAck(mode==WrongCid?45:44);
        if(mode==SameCountReplacedAndReturned){emitInd(44,2);emitInd(44,1);}}
    *out=reinterpret_cast<Transaction>(uintptr_t(17));return 0;
}
extern "C" int qmi_client_delete_async_txn(Client,Transaction){
    assert(false);return -17; // actual source uses release barrier only
}
extern "C" int qmi_client_release_async(Client h,Release cb,void*ctx){
    assert(h==HANDLE);++releases;rel=cb;relCtx=ctx;
    if(mode==ReleaseFailed)return -16;
    if(mode==ReleaseDelayed){std::lock_guard g(m);entered=true;cv.notify_all();return 0;}
    if(mode==RevokeDuringClose)emitInd(44,false);
    cb(ctx); // real async callback could be invoked before call returns
    if(mode==ReleaseBlocked){
        std::unique_lock lk(m);releaseFired=true;entered=true;cv.notify_all();
        cv.wait(lk,[]{return returnAllowed;});
    }
    return 0;
}
}
static void simple(Mode mode,Outcome want){
    reset(mode);auto q=query(1,1800);auto c=control(q);
    runMemberQuery(q,c,snapshot,nullptr);assert(laneReusable(*c)&&poll(*c)==want);
    if(mode==WrongPeer)assert(inits==0&&sends==0&&releases==0);
    else assert(inits==1&&sends==1&&releases==1);
}
static void lookupBlocked(bool init){
    reset(init?InitBlocked:LookupBlocked);
    auto q=query(2,90);auto c=control(q);std::thread t([&]{runMemberQuery(q,c,snapshot,nullptr);});
    waitEntered();untilExpired(q,c);busy();unblock();t.join();
    assert(laneReusable(*c)&&poll(*c)==Outcome::Timeout&&sends==0);
    if(init)assert(inits==1&&errorRegs==0&&releases==1);
    else assert(inits==0&&releases==0);
}
static void releaseBlocked(bool delayed){
    reset(delayed?ReleaseDelayed:ReleaseBlocked);
    auto q=query(3,700);auto c=control(q);std::thread t([&]{runMemberQuery(q,c,snapshot,nullptr);});
    waitEntered();waitPhase(*c,Phase::Closing);
    untilExpired(q,c);busy();
    if(delayed){assert(rel);rel(relCtx);}
    else {
        std::lock_guard g(m);assert(releaseFired);returnAllowed=true;cv.notify_all();
    }
    t.join();assert(laneReusable(*c)&&poll(*c)==Outcome::Timeout&&releases==1);
}
static void cancelBlocked(){
    reset(SendBlocked);auto q=query(4,1200);auto c=control(q);
    std::thread t([&]{runMemberQuery(q,c,snapshot,nullptr);});waitEntered();
    assert(cancel(*c)&&poll(*c)==Outcome::Cancelled);busy();unblock();t.join();
    assert(laneReusable(*c)&&poll(*c)==Outcome::Cancelled&&releases==1);
}
static void poisonChild(Mode which){
    reset(which);auto q=query(5,which==LookupFailedLate?90:1200);auto c=control(q);
    if(which==LookupFailedLate){
        std::thread t([&]{runMemberQuery(q,c,snapshot,nullptr);});
        waitEntered();untilExpired(q,c);unblock();t.join();
        assert(poll(*c)==Outcome::Timeout);
    }else{
        runMemberQuery(q,c,snapshot,nullptr);assert(poll(*c)==Outcome::Transport);
    }
    assert(c->currentPhase()==Phase::Poisoned&&!laneReusable(*c));
    if(which==InitFailed){
        c.reset(); // callback context still pinned: no request started
        emitInd(44,true);
    }
    if(which==LookupFailed||which==LookupFailedLate)assert(inits==0&&releases==0);
    busy();
}
int main(){
    simple(Good,Outcome::ProvisionalUnboundPeer);simple(WrongPeer,Outcome::Transport);
    simple(WrongCid,Outcome::Protocol);simple(ForeignErrorClient,Outcome::Protocol);simple(SameCountReplacedAndReturned,Outcome::Protocol);simple(RawTransportFailure,Outcome::Transport);
    simple(EpochChange,Outcome::Changed);simple(RevokeDuringClose,Outcome::Protocol);
    lookupBlocked(false);lookupBlocked(true);releaseBlocked(false);releaseBlocked(true);
    cancelBlocked();
    reset(Good);auto q=query(6,650);auto c=control(q);runMemberQuery(q,c,snapshot,nullptr);
    assert(poll(*c)==Outcome::ProvisionalUnboundPeer);untilExpired(q,c); // no stale observation
    for(Mode which:{InitFailed,ReleaseFailed,LookupFailed,LookupFailedLate}){
        pid_t child=fork();assert(child>=0);
        if(child==0){poisonChild(which);_exit(0);}
        int st=0;assert(waitpid(child,&st,0)==child&&WIFEXITED(st)&&WEXITSTATUS(st)==0);
    }
    std::cout<<"PASS actual wire parser + scripted CCI ABI/blocked lookup/init/send/release, real closure barrier, lookup/init/release poison and stale provisional result; no peer-confirmed membership or hardware\n";
}
