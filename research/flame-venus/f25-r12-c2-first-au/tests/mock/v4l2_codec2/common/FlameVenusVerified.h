#pragma once
// Test-only compile unit. Real service's production header remains false.
namespace android::flame_venus {inline constexpr bool kVerified=true;inline bool localProofGate(){return true;}inline constexpr uint32_t kWidth=320,kHeight=192;}
