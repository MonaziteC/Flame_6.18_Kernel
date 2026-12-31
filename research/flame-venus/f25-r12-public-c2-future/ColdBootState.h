// SPDX-License-Identifier: BSD-3-Clause
#pragma once
#include <stdint.h>

namespace flame::public_c2 {
enum class Phase { Prerequisites, Gate, Core, Decoder, Ready, Failed };
enum class Action { None, RequestGate, RequestCore, RequestDecoder, PublishReady, PublishFailed };
struct Snapshot {
    bool sameBoot=false, safeBase=false, prereqReady=false;
    bool gateModule=false, coreModule=false, decoderModule=false, encoderModule=false;
    bool gateReady=false, gateFailed=false, strictExclusive=false, unbound=false;
    bool hfiReady=false, coreFailed=false, publicAccess=false, uniquePhysicalDecoder=false;
};
// Only the worker's monotonic deadline determines the next action. No retries,
// no rollback, no forced module removal. State names are not proof by themselves.
class ColdBootState {
public:
    static constexpr int64_t kBudgetMs=25000;
    explicit ColdBootState(int64_t start) : deadline_(start>=0&&start<=INT64_MAX-kBudgetMs?start+kBudgetMs:-1) {}
    Phase phase() const {return phase_;}
    Action step(int64_t now,const Snapshot& s) {
        if(phase_==Phase::Ready||phase_==Phase::Failed)return Action::None;
        if(deadline_<0||now<0||now>=deadline_||!s.sameBoot||!s.safeBase||s.encoderModule||
           s.gateFailed||s.coreFailed)return fail();
        switch(phase_) {
        case Phase::Prerequisites:
            if(s.gateModule||s.coreModule||s.decoderModule)return fail();
            if(!s.prereqReady)return Action::None;
            phase_=Phase::Gate; return Action::RequestGate;
        case Phase::Gate:
            if(s.coreModule||s.decoderModule||!s.prereqReady)return fail();
            if(!s.gateReady)return Action::None;
            if(!s.gateModule||!s.strictExclusive||!s.unbound)return fail();
            phase_=Phase::Core; return Action::RequestCore;
        case Phase::Core:
            if(!s.gateModule||!s.gateReady||!s.strictExclusive||s.decoderModule||!s.prereqReady)return fail();
            if(!s.hfiReady)return Action::None;
            if(!s.coreModule||s.unbound)return fail();
            phase_=Phase::Decoder; return Action::RequestDecoder;
        case Phase::Decoder:
            if(!s.gateModule||!s.gateReady||!s.strictExclusive||!s.coreModule||!s.hfiReady||!s.prereqReady)return fail();
            if(!s.decoderModule||!s.publicAccess||!s.uniquePhysicalDecoder)return Action::None;
            phase_=Phase::Ready; return Action::PublishReady;
        default:return fail();
        }
    }
private:
    Action fail(){phase_=Phase::Failed;return Action::PublishFailed;}
    const int64_t deadline_;
    Phase phase_=Phase::Prerequisites;
};
} // namespace flame::public_c2
