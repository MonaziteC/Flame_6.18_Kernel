// SPDX-License-Identifier: BSD-3-Clause
#pragma once
namespace android::flame_encoder {
// Called under the queue mutex. No synthetic C2Work, no second EOS.
// A drain accepted while work remains must reserve the last real item,
// even if both buffer callbacks arrive before a free EOS input slot.
struct Finish {
    static constexpr bool admit(bool running,bool stopping,bool busy,bool closed,
                                bool pending,bool active) {
        return running && !stopping && !busy && !closed && (pending || active);
    }
    static constexpr bool reserve(bool requested,bool pending,bool active) {
        return requested && !pending && active;
    }
    static constexpr bool release(bool ebd,bool fbd,bool last,bool cleaned) {
        return ebd && fbd && (!last || cleaned);
    }
};
}
