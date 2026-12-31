/* SPDX-License-Identifier: Apache-2.0 */
#include "worker.h"
#include "cci_abi.h"
#include <algorithm>
#include <array>
#include <chrono>
#include <condition_variable>
#include <cstring>
#include <limits>
#include <mutex>
#include <time.h>
#include "wire_adapter.h"

namespace flame::cci {
struct WorkerAccess {
    static bool finish(Control& c,Outcome o){
        auto expected=Outcome::Pending;
        return c.result_.compare_exchange_strong(expected,o,
                  std::memory_order_acq_rel,std::memory_order_acquire);
    }
    static Outcome result(const Control&c){return c.result_.load(std::memory_order_acquire);}
    static void phase(Control&c,Phase p){c.phase_.store(p,std::memory_order_release);}
    static bool start(Control&c){
        auto expect=Phase::Queued;
        return c.phase_.compare_exchange_strong(expect,Phase::Checking);
    }
    static void setDeadline(Control&c,int64_t end){c.effectiveDeadlineMs_.store(end,std::memory_order_release);}
    static int64_t deadline(const Control&c){return c.effectiveDeadlineMs_.load(std::memory_order_acquire);}
};
namespace {
using Clock=std::chrono::steady_clock;
constexpr int64_t MaxAttemptMs=5000, StableMs=250;
constexpr unsigned ClientReq=0x20,ClientInd=0x21,ClientJumboInd=0x22;
constexpr uint32_t ServiceNumber=400,VersionInstance=1;
std::atomic<bool> laneUsed{false};

bool valid(const flame_ssc_snapshot&s) {
    return s.peer.sq_family==AF_QIPCRTR&&s.peer.sq_node!=QRTR_NODE_BCAST&&
        s.peer.sq_port>0&&s.peer.sq_port<QRTR_PORT_CTRL&&s.transport_generation&&
        s.physical_epoch==s.listener_epoch&&s.physical_running&&s.unique_ssc_advert&&
        s.listener_registered&&s.native_sdsp;
}
bool same(const flame_ssc_snapshot&a,const flame_ssc_snapshot&b) {
    return valid(a)&&valid(b)&&a.peer.sq_node==b.peer.sq_node&&a.peer.sq_port==b.peer.sq_port&&
        a.physical_epoch==b.physical_epoch&&a.listener_epoch==b.listener_epoch&&
        a.transport_generation==b.transport_generation;
}
bool live(const Control&c,int64_t end) {
    auto n=monotonicMs();
    return WorkerAccess::result(c)==Outcome::Pending&&n>=0&&n<end;
}
bool snapshotMatches(const Query&q,Control&c,flame_read_ssc_snapshot read,void*ctx) {
    flame_ssc_snapshot s{};
    return live(c,q.deadlineMs)&&read(ctx,&s,q.deadlineMs)==0&&
        same(q.endpoint,s)&&live(c,q.deadlineMs);
}
uint32_t le32(const uint8_t*p){
    return uint32_t(p[0])|(uint32_t(p[1])<<8)|(uint32_t(p[2])<<16)|(uint32_t(p[3])<<24);
}
bool matchService(const ServiceInfo&s,const Query&q) {
    // Actual CCI QRTR xport lookup writes 20B: xport ID (from actual result,
    // not hardcoded), version, instance, padding; 4 native LE u32 address.
    return s.bytes[1]==1&&s.bytes[2]==0&&s.bytes[3]==0&&
        le32(s.bytes+4)==ServiceNumber&&le32(s.bytes+8)==VersionInstance&&
        le32(s.bytes+12)==q.endpoint.peer.sq_node&&le32(s.bytes+16)==q.endpoint.peer.sq_port;
}
struct Context : std::enable_shared_from_this<Context> {
    const Query query;
    const std::shared_ptr<Control> ctl;
    std::mutex lock;
    std::condition_variable cv;
    // QCCI raw callback length is min(received,capacity); actual QMI header
    // length is 16-bit. Capacity 65536 means no valid packet can saturate.
    std::array<uint8_t,65536> response{};
    std::array<uint8_t,272> request{};
    std::unique_ptr<flame_cci_wire,decltype(&flame_cci_wire_free)> membership{
        flame_cci_wire_new(),flame_cci_wire_free};
    Client client=nullptr;
    bool queryStarted=false,releaseSeen=false,closing=false;
    bool responseSeen=false,transportLost=false,protocolFault=false;
    int64_t changedAt=-1;
    // Preserve one context if init fails after opening an internal client
    // without returning its handle; CCI has no public drain proof for that
    // failure. The process lane becomes Poisoned; no further allocation.
    std::shared_ptr<Context> pinned;
    Context(Query q,std::shared_ptr<Control> c):query(q),ctl(std::move(c)){}
};
flame_cci_wire_state status(const Context&c){
    return flame_cci_status(c.membership.get(),c.query.uid);
}
void responseCb(Client client,unsigned msg,void *buf,unsigned n,void*ctx,int transport) {
    // Worker owns and pins Context before CCI can invoke a callback. A local
    // shared reference covers callback exit even if owner observes final release.
    auto c=static_cast<Context*>(ctx)->shared_from_this();
    std::lock_guard g(c->lock);
    if(c->closing||!live(*c->ctl,c->query.deadlineMs))return;
    if(c->responseSeen||!c->queryStarted||client!=c->client||msg!=ClientReq) {
        c->protocolFault=true;
    } else if(transport!=0) c->transportLost=true;
    else if(buf!=c->response.data()||n>=c->response.size()||!n||
            !flame_cci_feed_ack(c->membership.get(),static_cast<const uint8_t*>(buf),n))
        c->protocolFault=true;
    else c->changedAt=monotonicMs();
    c->responseSeen=true;c->cv.notify_all();
}
void indicationCb(Client client,unsigned msg,void*buf,unsigned n,void*ctx) {
    auto c=static_cast<Context*>(ctx)->shared_from_this();
    std::lock_guard g(c->lock);
    // Process actual queued revocation even during Closing; a late
    // event never upgrades a previously failed query.
    if(!c->queryStarted||!live(*c->ctl,c->query.deadlineMs))return;
    auto before=status(*c);
    if(client!=c->client||(msg!=ClientInd&&msg!=ClientJumboInd)||
       !buf||!n||n>65535||!flame_cci_feed_indication(c->membership.get(),c->query.datatype,
                                     static_cast<const uint8_t*>(buf),n))c->protocolFault=true;
    else {
        auto after=status(*c);
        if(!before.seen||before.count!=after.count||before.present!=after.present||c->changedAt<0)c->changedAt=monotonicMs();
    }
    c->cv.notify_all();
}
void errorCb(Client client,int /* real CCI error code */,void*ctx) {
    auto c=static_cast<Context*>(ctx)->shared_from_this();
    std::lock_guard g(c->lock);
    if(client!=c->client)c->protocolFault=true;
    else c->transportLost=true;
    c->cv.notify_all();
}
void releaseCb(void*ctx) {
    auto c=static_cast<Context*>(ctx)->shared_from_this();
    std::lock_guard g(c->lock);
    if(!c->closing){c->protocolFault=true;c->cv.notify_all();return;}
    c->releaseSeen=true;c->cv.notify_all();
}
void setPhase(Control&c,Phase phase){WorkerAccess::phase(c,phase);}
void closeWithoutClient(Control&c,Outcome result) {
    WorkerAccess::finish(c,result);
    laneUsed.store(false,std::memory_order_release);
    setPhase(c,Phase::Closed);
}
void poison(Control&c,Outcome result) {
    WorkerAccess::finish(c,result);
    // laneUsed remains true and pinned Context stays alive; only real worker
    // process exit/reap can re-open this irreducibly uncertain lane.
    setPhase(c,Phase::Poisoned);
}
} // namespace

int64_t monotonicMs(){
    timespec ts{};
    if(clock_gettime(CLOCK_MONOTONIC,&ts)||ts.tv_sec<0||
       ts.tv_sec>(std::numeric_limits<int64_t>::max()-999)/1000)return -1;
    return static_cast<int64_t>(ts.tv_sec)*1000+ts.tv_nsec/1000000;
}
Outcome poll(Control&c){
    auto now=monotonicMs();
    if(now<0||now>=WorkerAccess::deadline(c)){
        WorkerAccess::finish(c,Outcome::Timeout);
        return Outcome::Timeout; // never consume a stale published observation
    }
    auto result=WorkerAccess::result(c);
    now=monotonicMs();
    if(now<0||now>=WorkerAccess::deadline(c)){
        WorkerAccess::finish(c,Outcome::Timeout);return Outcome::Timeout;
    }
    return result;
}
bool cancel(Control&c){return WorkerAccess::finish(c,Outcome::Cancelled);}
bool laneReusable(const Control&c){
    return c.currentPhase()==Phase::Closed&&
           !laneUsed.load(std::memory_order_acquire);
}

void runMemberQuery(const Query&input,std::shared_ptr<Control> ctl,
                    flame_read_ssc_snapshot read,void*ctx){
    if(!ctl)return;
    if(!WorkerAccess::start(*ctl))return;
    auto start=monotonicMs();
    if(start<0||start>std::numeric_limits<int64_t>::max()-MaxAttemptMs||
       !valid(input.endpoint)||!input.requestId||input.requestId!=ctl->requestId||
       input.deadlineMs!=ctl->requestedDeadlineMs||!read||
       !flame_cci_valid_query_name(input.datatype,sizeof input.datatype)||
       !flame_cci_valid_uid(input.uid)){
        WorkerAccess::finish(*ctl,Outcome::Invalid);setPhase(*ctl,Phase::Closed);return;
    }
    Query q=input;q.deadlineMs=std::min(q.deadlineMs,start+MaxAttemptMs);
    WorkerAccess::setDeadline(*ctl,q.deadlineMs);
    if(!live(*ctl,q.deadlineMs)){WorkerAccess::finish(*ctl,Outcome::Timeout);setPhase(*ctl,Phase::Closed);return;}
    bool free=false;
    if(!laneUsed.compare_exchange_strong(free,true)){
        WorkerAccess::finish(*ctl,Outcome::Busy);setPhase(*ctl,Phase::Poisoned);return;
    }
    if(!snapshotMatches(q,*ctl,read,ctx)){closeWithoutClient(*ctl,Outcome::Changed);return;}
    setPhase(*ctl,Phase::Lookup);
    Service service=SNS_CLIENT_SVC_get_service_object_internal_v01(1,3,6);
    if(!service){closeWithoutClient(*ctl,Outcome::Transport);return;}
    ServiceInfo info[5]{};
    unsigned entries=5,total=0;
    // True CCI legacy service lookup can block under its global mutex. This
    // function MUST be a persistent worker outside all foreground HAL locks.
    int rc=qmi_client_get_service_list(service,info,&entries,&total);
    if(rc){
        // Actual legacy QRTR lookup errors c718/c834 can escape without
        // closing the global lookup socket, and rc cannot distinguish this
        // from empty discovery. Do not allow stale lookup traffic or retry.
        poison(*ctl,live(*ctl,q.deadlineMs)?Outcome::Transport:Outcome::Timeout);return;
    }
    if(!live(*ctl,q.deadlineMs)){closeWithoutClient(*ctl,Outcome::Timeout);return;}
    if(entries!=1||total!=1||!matchService(info[0],q)){
        closeWithoutClient(*ctl,Outcome::Transport);return;
    }
    if(!snapshotMatches(q,*ctl,read,ctx)){closeWithoutClient(*ctl,Outcome::Changed);return;}

    std::shared_ptr<Context> c;
    try {c=std::make_shared<Context>(q,ctl);}
    catch(...) {closeWithoutClient(*ctl,Outcome::Transport);return;}
    if(!c->membership){closeWithoutClient(*ctl,Outcome::Transport);return;}
    c->pinned=c;
    setPhase(*ctl,Phase::Connecting);
    Client client=nullptr;
    // Connected QCCI type2 ignores OS notifier params on exact R10; avoid
    // guessing a private layout. init itself may do multiple global lookups.
    rc=qmi_client_init(&info[0],service,indicationCb,c.get(),nullptr,&client);
    if(rc||!client){
        // Actual init failure may have opened/retired internal xport and not
        // returned a client handle for explicit release proof. Keep callback
        // context alive; no overlapping or blind retry in this process.
        poison(*ctl,Outcome::Transport);return;
    }
    {std::lock_guard g(c->lock);c->client=client;}
    Outcome decision=Outcome::Transport;
    rc=-1;
    if(live(*ctl,q.deadlineMs))rc=qmi_client_register_error_cb(client,errorCb,c.get());
    if(!rc&&live(*ctl,q.deadlineMs)&&snapshotMatches(q,*ctl,read,ctx)){
        size_t requestLen=0;
        if(flame_cci_make_suid_request(q.datatype,c->request.data(),c->request.size(),&requestLen)){
            bool mayQuery=false;
            {std::lock_guard g(c->lock);mayQuery=!c->transportLost&&live(*ctl,q.deadlineMs);c->queryStarted=mayQuery;}
            if(mayQuery&&live(*ctl,q.deadlineMs)){
                setPhase(*ctl,Phase::Querying);
                Transaction txn=nullptr;
                // A cancellation racing the final check may already have
                // submitted this read-only request; its result is retired.
                rc=live(*ctl,q.deadlineMs)?qmi_client_send_raw_msg_async(client,ClientReq,c->request.data(),
                    static_cast<unsigned>(requestLen),c->response.data(),
                    static_cast<unsigned>(c->response.size()),responseCb,c.get(),&txn):-1;
                if(!rc&&txn){
                    std::unique_lock lk(c->lock);
                    // No release, delete, or CCI reentrancy under callback
                    // lock (actual vendor can call callbacks under CCI lock).
                    for(;;){
                        auto now=monotonicMs();
                        if(c->transportLost){decision=Outcome::Transport;break;}
                        auto current=status(*c);
                        if(c->protocolFault||current.fault){decision=Outcome::Protocol;break;}
                        if(!live(*ctl,q.deadlineMs)||now<0||now>=q.deadlineMs){
                            decision=current.ack&&current.seen&&!current.present
                                ?Outcome::NotPresent:Outcome::Timeout;break;
                        }
                        if(current.present&&c->changedAt>=0&&now>=c->changedAt&&now-c->changedAt>=StableMs){
                            // Actual CCI receives a sockaddr but ignores source in
                            // qmi_cci_xport_recv; no public callback peer.
                            // This is only a positive unbound observation,
                            // never a ConfirmedMembership or config receipt.
                            decision=Outcome::ProvisionalUnboundPeer;break;
                        }
                        auto remaining=q.deadlineMs-now;
                        // Bounded wake to notice foreground cancellation even
                        // when no callback arrives. Never extend absolute end.
                        c->cv.wait_for(lk,std::chrono::milliseconds(std::min<int64_t>(remaining,50)));
                    }
                }
                // Do not delete txn independently while callback may run;
                // actual release is the sole retirement barrier for this
                // one read-only subscription/connection. Memory pinned below.
            }
        }else decision=Outcome::Invalid;
    }else if(!live(*ctl,q.deadlineMs))decision=Outcome::Timeout;
    else if(!rc)decision=Outcome::Changed;

    {std::lock_guard g(c->lock);c->closing=true;}
    setPhase(*ctl,Phase::Closing);
    // Invokes actual CCI xport_close; may block. Unlike stock synchronous
    // release, callback gives explicit final release proof. No foreground
    // call or join. Context stays pinned even if caller cancels/times out.
    rc=qmi_client_release_async(client,releaseCb,c.get());
    if(rc){poison(*ctl,Outcome::Transport);return;}
    {
        std::unique_lock lk(c->lock);
        while(!c->releaseSeen){
            if(!live(*ctl,q.deadlineMs)) {
                WorkerAccess::finish(*ctl,Outcome::Timeout);
                // Deadline retires result, NOT memory/transport. Wait for
                // actual release completion on isolated worker only.
                c->cv.wait(lk,[&]{return c->releaseSeen;});
            }else c->cv.wait_for(lk,std::chrono::milliseconds(50));
        }
        if(c->transportLost)decision=Outcome::Transport;
        auto current=status(*c);
        if(c->protocolFault||current.fault||
           (decision==Outcome::ProvisionalUnboundPeer&&!current.present))decision=Outcome::Protocol;
    }
    // API returned success and actual release callback completed ownership.
    // Callback has its own local ref until return. No further CCI call uses c.
    c->pinned.reset();
    if(decision==Outcome::ProvisionalUnboundPeer&&!snapshotMatches(q,*ctl,read,ctx))
        decision=live(*ctl,q.deadlineMs)?Outcome::Changed:Outcome::Timeout;
    if(!live(*ctl,q.deadlineMs))WorkerAccess::finish(*ctl,Outcome::Timeout);
    else WorkerAccess::finish(*ctl,decision);
    laneUsed.store(false,std::memory_order_release);
    setPhase(*ctl,Phase::Closed);
}
} // namespace flame::cci
