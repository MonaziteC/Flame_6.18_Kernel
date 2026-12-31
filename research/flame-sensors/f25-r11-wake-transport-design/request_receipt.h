/* SPDX-License-Identifier: Apache-2.0
 * Per-request CCI ownership, confirmation and retirement contract.
 * Requires actual generated SNS_CLIENT IDL Response type; no inferred layout.
 */
#pragma once
#include <cstdint>
#include <limits>
#include <optional>
#include "recovery_policy.h"

namespace flame::ssc {
struct SensorUid {
    uint64_t lo=0,hi=0;
    bool valid()const{return (lo||hi)&&!(lo==UINT64_C(0xabababababababab)&&hi==UINT64_C(0xabababababababab));}
    bool operator==(SensorUid x)const{return lo==x.lo&&hi==x.hi;}
};
struct ConfirmedMembership {
    Token token{};
    SensorUid uid{};
    uint64_t requestId=0;
    int64_t verifiedNs=-1;
    // True only from the bounded actual SUID lookup in worker, after
    // peer/client ACK and stable generation-specific membership verification.
    bool actualMatch=false;
};
struct DecodedAck {
    // Decoded from real generated CCI response by adapter. Not a bool inferred
    // from a successful async submission or only the optional SNS result.
    bool decoded=false,hasClient=false,hasSnsResult=false;
    uint16_t qmiResult=0xffff,qmiError=0xffff;
    uint64_t clientId=0;
    int32_t snsResult=-1;
    bool good()const{return decoded&&hasClient&&
        qmiResult==0&&qmiError==0&&(!hasSnsResult||snsResult==0);}
};
enum class AckState { Waiting, Confirmed, Failed };

class ConfirmedConfig {
public:
    ConfirmedConfig(const ConfirmedConfig&)=delete;
    ConfirmedConfig& operator=(const ConfirmedConfig&)=delete;
    ConfirmedConfig(ConfirmedConfig&& r) noexcept:
        ticket_(r.ticket_),uid_(r.uid_),remoteClient_(r.remoteClient_),valid_(r.valid_){
        r.valid_=false;
    }
    bool matches(const RequestTicket& t,SensorUid uid)const{
        return valid_&&same(ticket_.token,t.token)&&ticket_.op==t.op&&
            ticket_.transaction==t.transaction&&ticket_.startedNs==t.startedNs&&
            ticket_.deadlineNs==t.deadlineNs&&uid_==uid;
    }
    uint64_t remoteClient()const{return remoteClient_;}
private:
    template<class Response> friend class RequestSlot;
    friend class ActivationState;
    ConfirmedConfig(RequestTicket t,SensorUid uid,uint64_t remote):
        ticket_(t),uid_(uid),remoteClient_(remote),valid_(true){}
    RequestTicket ticket_;
    SensorUid uid_;
    uint64_t remoteClient_;
    bool valid_;
};

// Owner serializes callback/publish/retirement operations; the CCI worker
// never acquires a sensor object's mutex to deliver this receipt. Keep the
// actual typed response storage and unique callback context alive until
// genuine CCI callback drainage/release completes. A failed deadline retires
// the ticket but is NOT proof storage can yet be freed or reused.
template<class Response>
class RequestSlot {
public:
    using Client=uintptr_t;
    RequestSlot(RequestTicket t, Client client, SensorUid uid):
        ticket_(t),client_(client),uid_(uid){}
    RequestSlot(const RequestSlot&)=delete;
    RequestSlot& operator=(const RequestSlot&)=delete;
    Response* responseStorage(){return &response_;}
    const RequestTicket& ticket()const{return ticket_;}
    // For CCI pass &slot as the unique per-request callback context. Never
    // use the whole connection pointer/shared response buffer as stock does.
    // A callback may race ahead of async send return; commit only after both.
    // decode(const Response&) validates the generated IDL result/error
    // and optional SNS fields; never call it for a short or failed callback.
    template<class Decode>
    bool callback(Token current,Client client,unsigned msgId,
                  const void* actualResp,unsigned actualLength,
                  int transportStatus,Decode decode,int64_t now) {
        if(callbackSeen_||retired_||!live(current,now))return false;
        callbackSeen_=true;
        if(!ticket_.transaction||!uid_.valid()||!client_||client!=client_||
           msgId!=0x20||actualResp!=&response_||actualLength!=sizeof(Response)||
           transportStatus!=0)return false;
        const DecodedAck ack=decode(response_);
        callbackGood_=ack.good();
        if(callbackGood_)remoteClient_=ack.clientId;
        return callbackGood_;
    }
    bool submitted(Token current,int transportStatus,uintptr_t txn,int64_t now){
        if(sendReturned_||retired_||!live(current,now))return false;
        sendReturned_=true;
        sendGood_=ticket_.transaction&&uid_.valid()&&client_&&transportStatus==0&&txn;
        cciTxn_=txn;
        return sendGood_;
    }
    AckState state(Token current,int64_t now)const{
        if(retired_||!live(current,now)||(sendReturned_&&!sendGood_)||
           (callbackSeen_&&!callbackGood_))return AckState::Failed;
        return sendGood_&&callbackGood_?AckState::Confirmed:AckState::Waiting;
    }
    std::optional<ConfirmedConfig> consume(Token current,int64_t now){
        if(state(current,now)!=AckState::Confirmed)return {};
        retired_=true;
        return ConfirmedConfig(ticket_,uid_,remoteClient_);
    }
    void retire(){retired_=true;}
    uintptr_t cciTxn()const{return cciTxn_;}
private:
    bool live(Token current,int64_t now)const{
        return same(current,ticket_.token)&&now>=ticket_.startedNs&&now<ticket_.deadlineNs;
    }
    RequestTicket ticket_;
    Client client_;
    SensorUid uid_;
    Response response_{}; // actual per-transaction IDL storage; caller pins lifetime
    uintptr_t cciTxn_=0;
    uint64_t remoteClient_=0;
    bool sendReturned_=false,sendGood_=false,callbackSeen_=false,
        callbackGood_=false,retired_=false;
};

// Actual existing Android sensor identity is retained across recovery.
// A membership witness never clears a reset. Only a matching, correlated
// accepted configuration on that same connection (and a still-required
// foreground/background request) may change the reset/active state.
// The class does not perform CCI I/O or fabricate sample events.
class ActivationState {
public:
    explicit ActivationState(SensorUid uid):uid_(uid){}
    bool resetRequired()const{return reset_;}
    bool remoteActiveConfirmed()const{return active_&&!reset_;}
    void onRealTransportLoss(){
        reset_=true;active_=false;membership_.reset();advance();
    }
    bool acceptMembership(const ConfirmedMembership& m,Token current,int64_t now){
        if(exhausted_||!uid_.valid()||!(m.uid==uid_)||!m.actualMatch||!m.requestId||
           !same(m.token,current)||m.verifiedNs<0||now<m.verifiedNs||
           now-m.verifiedNs>requestWindow)return false;
        membership_=m;return true;
    }
    bool mayActivate(const RequestTicket& t,Token current,int64_t now)const{
        if(exhausted_||!uid_.valid()||t.op!=Op::Activate||!t.transaction||
           !same(t.token,current)||now<t.startedNs||now>=t.deadlineNs)return false;
        return !reset_||(membership_&&same(membership_->token,t.token)&&
                now>=membership_->verifiedNs&&now-membership_->verifiedNs<requestWindow);
    }
    uint64_t revision()const{return revision_;}
    // Cancel intent (including actual deactivate during outage) invalidates
    // pending enable completion. Remote stop is not asserted until real ACK.
    void cancelActivation(){advance();membership_.reset();reset_=true;active_=false;}
    bool commitActivation(const RequestTicket& t,Token current,int64_t now,
                          uint64_t revision,std::optional<ConfirmedConfig> receipt){
        if(revision!=revision_||!receipt||!receipt->matches(t,uid_)||
           !mayActivate(t,current,now))return false;
        receipt->valid_=false;
        advance();
        if(exhausted_)return false;
        reset_=false;active_=true;membership_.reset();return true;
    }
private:
    void advance(){
        if(revision_==std::numeric_limits<uint64_t>::max()){
            exhausted_=true;reset_=true;active_=false;
        }else ++revision_;
    }
    SensorUid uid_;
    bool active_=false,reset_=true,exhausted_=false;
    uint64_t revision_=0;  // no wrapping reuse
    std::optional<ConfirmedMembership> membership_;
};
} // namespace flame::ssc
