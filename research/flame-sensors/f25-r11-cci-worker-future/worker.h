/* SPDX-License-Identifier: Apache-2.0 */
#pragma once
#include <atomic>
#include <cstdint>
#include <memory>
#include "suid_once.h"
namespace flame::cci {

// One dedicated source adapter/process lane, never run from a HAL mutex or
// HIDL binder thread. In the future a small IPC frontend carries this result
// back to the parent. The actual vendor raw callback omits source peer and
// does not verify it internally, so a positive probe is provisional only.
// It cannot satisfy the independent strict membership/activation receipt.
enum class Outcome : uint8_t {
    Pending, ProvisionalUnboundPeer, NotPresent, Timeout, Cancelled, Transport, Protocol,
    Changed, Busy, Invalid
};
enum class Phase : uint8_t {
    Queued, Checking, Lookup, Connecting, Querying, Closing, Closed, Poisoned
};
struct Query {
    flame_ssc_snapshot endpoint{};
    flame_suid uid{};
    char datatype[64]{};
    uint64_t requestId=0;
    int64_t deadlineMs=0;
};
class Control {
public:
    const uint64_t requestId;
    const int64_t requestedDeadlineMs;
    Control(uint64_t id,int64_t end):requestId(id),requestedDeadlineMs(end),effectiveDeadlineMs_(end){}
    Phase currentPhase()const{return phase_.load(std::memory_order_acquire);}
private:
    friend struct WorkerAccess;
    std::atomic<int64_t> effectiveDeadlineMs_;
    std::atomic<Outcome> result_{Outcome::Pending};
    std::atomic<Phase> phase_{Phase::Queued};
};
static_assert(std::atomic<int64_t>::is_always_lock_free);
static_assert(std::atomic<Outcome>::is_always_lock_free);
static_assert(std::atomic<Phase>::is_always_lock_free);
int64_t monotonicMs();
// Poll/cancel do not await QCCI, mutex, callback drainage or release.
Outcome poll(Control&);
bool cancel(Control&);
bool laneReusable(const Control&);

// Worker must retain the shared Control for the entire call; snapshot
// callback context must be worker-owned (not a HAL sensor pointer).
// Exactly one live/closing worker globally in this isolated process.
// If CCI lookup/init/release fails without demonstrable closure, poison the lane,
// retain callback memory and refuse overlap; only proven worker-process exit
// and reap can reset local ownership. This is not proof remote membership
// or DSP client retirement; future activation requires true epoch/remote
// connection proof. No forced hardware action or retry.
void runMemberQuery(const Query&,std::shared_ptr<Control>,
                    flame_read_ssc_snapshot readSnapshot,void *workerContext);

} // namespace flame::cci
