// SPDX-License-Identifier: BSD-3-Clause
#pragma once
#include <cstddef>
#include <cstdint>
#include <cstring>
#include <limits>

namespace android::flame_venus {
// A bounded Annex-B parser, used only to merge separate codec-config data
// into the *first real IDR access unit*. Never synthesizes NAL bytes or frames.
constexpr size_t kMaxInitialCsd = 64 * 1024;
inline size_t startCode(const uint8_t* p, size_t n, size_t i) {
    if (!p || i > n || n-i < 3 || p[i] || p[i+1]) return 0;
    if (p[i+2] == 1) return 3;
    return n-i >= 4 && !p[i+2] && p[i+3] == 1 ? 4 : 0;
}
inline size_t nextNal(const uint8_t* p,size_t n,size_t from) {
    for(size_t i=from;i<n;++i) if(startCode(p,n,i)) return i;
    return n;
}
inline bool csdAnnexB(const uint8_t* p,size_t n) {
    if (!p || !n || n>kMaxInitialCsd) return false;
    bool sps=false,pps=false;
    for(size_t off=0;off<n;) {
        const size_t h=startCode(p,n,off);
        if(!h || n-off<=h) return false;
        const uint8_t nal=p[off+h];
        const size_t next=nextNal(p,n,off+h+1);
        if(nal&0x80 || next-off<=h+1) return false;
        if((nal&31)==7) sps=true;
        else if((nal&31)==8 && sps) pps=true;
        else return false; // fixed local H264 config only; no silent discard
        off=next;
    }
    return sps&&pps;
}
inline bool firstIdrAnnexB(const uint8_t* p,size_t n,size_t* insert) {
    if(!p || !n || !insert) return false;
    *insert=0;
    bool idr=false;
    for(size_t off=0;off<n;) {
        const size_t h=startCode(p,n,off);
        if(!h || n-off<=h) return false;
        const uint8_t nal=p[off+h];
        const size_t next=nextNal(p,n,off+h+1);
        if(nal&0x80 || next-off<=h+1) return false;
        const unsigned type=nal&31;
        if(type==9) { if(off || next==n) return false; *insert=next; }
        else if(type==5) idr=true;
        // Preserve any existing SPS/PPS only when there is NO separate CSD.
        // With separate CSD the caller accepts a single non-conflicting copy.
        else if(type!=6 && type!=12) return false;
        off=next;
    }
    return idr;
}
inline bool mergeInitialAu(void* dst,size_t capacity,
                           const uint8_t* frame,size_t frameSize,
                           const uint8_t* csd,size_t csdSize,size_t* mergedSize) {
    size_t insert=0;
    if(!dst || !mergedSize || !csdAnnexB(csd,csdSize) ||
       !firstIdrAnnexB(frame,frameSize,&insert) || frameSize>capacity ||
       csdSize>capacity-frameSize || frameSize+csdSize>std::numeric_limits<uint32_t>::max()) return false;
    auto* out=static_cast<uint8_t*>(dst);
    std::memcpy(out,frame,insert);
    std::memcpy(out+insert,csd,csdSize);
    std::memcpy(out+insert+csdSize,frame+insert,frameSize-insert);
    *mergedSize=frameSize+csdSize;
    return true;
}
} // namespace android::flame_venus
