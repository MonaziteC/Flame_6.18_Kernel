/* SPDX-License-Identifier: Apache-2.0 */
#include "request_receipt.h"
#include <cassert>
#include <iostream>
#include <utility>
using namespace flame::ssc;
struct FixtureResponse { char data[32]; }; // synthetic fixture, NOT actual IDL
static Token token{7,3,{5,100}},newToken{8,4,{5,100}};
static SensorUid uid{13,27};
static RequestTicket ticket{token,Op::Activate,9,100,100+requestWindow};
static DecodedAck yes{true,true,true,0,0,42,0};
static auto good=[](const FixtureResponse&){return yes;};
static auto not_called=[](const FixtureResponse&)->DecodedAck{assert(false);return {};};
using Slot=RequestSlot<FixtureResponse>;
int main(){
    Slot s(ticket,8,uid);
    assert(s.state(token,101)==AckState::Waiting);
    assert(s.callback(token,8,0x20,s.responseStorage(),sizeof(FixtureResponse),0,good,102));
    assert(s.state(token,103)==AckState::Waiting);
    assert(s.submitted(token,0,31,104));assert(s.state(token,105)==AckState::Confirmed);
    assert(!s.callback(token,8,0x20,s.responseStorage(),sizeof(FixtureResponse),0,good,106));
    auto receipt=s.consume(token,107);
    assert(receipt&&receipt->remoteClient()==42);assert(!s.consume(token,108));
    Slot err(ticket,8,uid);assert(err.submitted(token,0,31,104));
    assert(!err.callback(token,8,0x20,err.responseStorage(),sizeof(FixtureResponse),-1,not_called,105));
    assert(err.state(token,106)==AckState::Failed);
    Slot late(ticket,8,uid);assert(late.submitted(token,0,31,104));
    assert(!late.callback(newToken,8,0x20,late.responseStorage(),sizeof(FixtureResponse),0,good,105));
    assert(late.state(newToken,106)==AckState::Failed);late.retire();
    Slot shortResp(ticket,8,uid);
    assert(!shortResp.callback(token,8,0x20,shortResp.responseStorage(),2,0,not_called,105));
    assert(shortResp.state(token,106)==AckState::Failed);
    Slot wrongReq(ticket,8,uid);
    assert(!wrongReq.callback(token,8,0x20,s.responseStorage(),sizeof(FixtureResponse),0,not_called,105));
    Slot noClient(ticket,8,uid);auto ack=yes;ack.hasClient=false;
    assert(!noClient.callback(token,8,0x20,noClient.responseStorage(),sizeof(FixtureResponse),0,[&](const FixtureResponse&){return ack;},105));
    Slot dspErr(ticket,8,uid);ack=yes;ack.snsResult=2;
    assert(!dspErr.callback(token,8,0x20,dspErr.responseStorage(),sizeof(FixtureResponse),0,[&](const FixtureResponse&){return ack;},105));
    Slot cciErr(ticket,8,uid);
    assert(cciErr.callback(token,8,0x20,cciErr.responseStorage(),sizeof(FixtureResponse),0,good,105));
    assert(!cciErr.submitted(token,-1,31,106));assert(!cciErr.consume(token,107));
    Slot timeout(ticket,8,uid);assert(timeout.submitted(token,0,31,104));
    assert(!timeout.callback(token,8,0x20,timeout.responseStorage(),sizeof(FixtureResponse),0,good,ticket.deadlineNs));
    assert(timeout.state(token,ticket.deadlineNs)==AckState::Failed);
    ActivationState a(uid);assert(a.resetRequired()&&!a.mayActivate(ticket,token,105));
    assert(!a.acceptMembership({newToken,uid,3,100,true},token,105));
    assert(!a.acceptMembership({token,{13,99},3,100,true},token,105));
    assert(a.acceptMembership({token,uid,3,100,true},token,105));assert(a.resetRequired());
    assert(!a.commitActivation(ticket,token,106,a.revision(),{}));
    auto rev=a.revision();a.cancelActivation();
    assert(!a.commitActivation(ticket,token,106,rev,std::move(receipt)));assert(a.resetRequired());
    assert(a.acceptMembership({token,uid,4,107,true},token,108));
    auto t2=ticket;t2.transaction=10;
    Slot s2(t2,8,uid);
    assert(s2.submitted(token,0,42,108));
    assert(s2.callback(token,8,0x20,s2.responseStorage(),sizeof(FixtureResponse),0,good,108));
    assert(a.commitActivation(t2,token,109,a.revision(),s2.consume(token,109)));
    assert(a.remoteActiveConfirmed()&&!a.resetRequired());
    a.onRealTransportLoss();assert(!a.remoteActiveConfirmed()&&a.resetRequired());
    std::cout<<"PASS scripted request ownership/transport and DSP ACK/epoch/cancel; no physical claims\n";
}
