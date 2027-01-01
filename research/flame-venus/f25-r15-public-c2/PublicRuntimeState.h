// SPDX-License-Identifier: BSD-3-Clause
#pragma once
#include <atomic>
#include <cstdint>
namespace flame::public_c2 {
enum class Runtime : uint32_t { Pending, Probing, Ready, Failed };
class RuntimeState {
public:
    Runtime get() const {return state_.load(std::memory_order_acquire);}
    bool beginProbe() {auto e=Runtime::Pending;return state_.compare_exchange_strong(e,Runtime::Probing,std::memory_order_release,std::memory_order_relaxed);}
    bool ready() {auto e=Runtime::Probing;return state_.compare_exchange_strong(e,Runtime::Ready,std::memory_order_release,std::memory_order_relaxed);}
    void fail() {state_.store(Runtime::Failed,std::memory_order_release);}
    bool canProbe() const {const auto s=get();return s==Runtime::Probing||s==Runtime::Ready;}
    bool canCreate() const {return get()==Runtime::Ready;}
private:
    std::atomic<Runtime> state_{Runtime::Pending};
};
}
