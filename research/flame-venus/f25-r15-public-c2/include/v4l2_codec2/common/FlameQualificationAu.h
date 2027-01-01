// SPDX-License-Identifier: BSD-3-Clause
#pragma once
#include <v4l2_codec2/common/FlameFirstAu.h>
#include <array>
#include <cstddef>
#include <cstdint>
#include <cstring>
namespace android::flame_venus {
// The first ordinary Android/HIDL qualification is deliberately only the
// measured parameter-set family, not arbitrary Level3 streams. The exact
// SPS/PPS are from our generated synthetic non-audio 320x192 fixture.
inline constexpr std::array<uint8_t,21> kQualifiedSps={0x67,0x42,0xc0,0x1e,0xda,0x05,0x06,0x68,0x40,0x00,0x00,0x03,0x00,0x40,0x00,0x00,0x04,0x23,0xc5,0x8b,0xa8};
inline constexpr std::array<uint8_t,5> kQualifiedPps={0x68,0xce,0x02,0xbc,0x80};
inline constexpr size_t kQualifiedMaximumAu=884;
class SlicePrefixReader {
public:
    SlicePrefixReader(const uint8_t* p,size_t n):p_(p),n_(n){}
    bool bit(unsigned& b){
        if(!left_){
            if(pos_>=n_)return false;
            uint8_t c=p_[pos_++];
            if(zero_>=2&&c==3){if(pos_>=n_||p_[pos_]>3)return false;c=p_[pos_++];zero_=0;}
            zero_=c==0?zero_+1:0;byte_=c;left_=8;
        }
        b=(byte_>>(--left_))&1;return true;
    }
    bool ue(uint32_t& v){unsigned b=0,n=0;while(bit(b)&&!b){if(++n>15)return false;}if(!b)return false;v=(1u<<n)-1;for(unsigned i=0;i<n;i++){if(!bit(b))return false;v+=b<<(n-i-1);}return true;}
private:const uint8_t* p_;size_t n_,pos_=0;unsigned left_=0,zero_=0;uint8_t byte_=0;
};
inline bool qualifiedAccessUnit(const uint8_t* p,size_t n,bool first) {
    if(!p||!n||n>kQualifiedMaximumAu)return false;
    bool sps=false,pps=false,hasAud=false,vcl=false;unsigned count=0;
    for(size_t off=0;off<n;){
        size_t h=startCode(p,n,off);if(!h||n-off<=h+1||++count>16)return false;
        size_t next=nextNal(p,n,off+h+1);if(next<=off+h+1)return false;
        const auto* nal=p+off+h;const size_t len=next-off-h;unsigned type=nal[0]&31;
        if(nal[0]&0x80)return false;
        if(type==9){if(off||hasAud||vcl)return false;hasAud=true;}
        else if(type==7){if(vcl||sps||pps||len!=kQualifiedSps.size()||memcmp(nal,kQualifiedSps.data(),len))return false;sps=true;}
        else if(type==8){if(vcl||!sps||pps||len!=kQualifiedPps.size()||memcmp(nal,kQualifiedPps.data(),len))return false;pps=true;}
        else if(type==6||type==12){if(vcl)return false;}
        else if(type==1||type==5){
            if(vcl||((first||type==5)&&(!sps||!pps))||(first&&type!=5))return false;
            SlicePrefixReader rd(nal+1,len-1);uint32_t mb=0,slice=0,ppsId=0;
            if(!rd.ue(mb)||!rd.ue(slice)||!rd.ue(ppsId)||mb!=0||ppsId!=0||slice>9||
               (slice%5!=0&&slice%5!=2)||(type==5&&slice%5!=2))return false;
            vcl=true;
        }else return false;
        off=next;
    }
    return vcl&&(sps==pps);
}
}
