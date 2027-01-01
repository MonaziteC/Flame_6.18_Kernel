#include <cassert>
#include <cstring>
#include <iostream>
#include <limits>
#include <random>
#include "libcamera/internal/software_isp/flame_isp_receipt.h"
using namespace libcamera;
using ipa::soft::FlameIspReceipt;
static FlameIspReceipt receipt(bool ccm)
{
    FlameIspReceipt r;
    r.epoch=1; r.frame=42; r.ccm=ccm;
    r.redGain=1.2f; r.greenGain=1.f; r.blueGain=2.1f; r.black=16;
    return r;
}
static bool equal(const DebayerParams &a,const DebayerParams &b,bool ccm)
{
    if(!ccm) return a.red==b.red&&a.green==b.green&&a.blue==b.blue;
    if(a.gammaLut!=b.gammaLut)return false;
    for(size_t i=0;i<256;i++)for(auto x : {0,1,2}){
        const auto &c=x==0?a.redCcm[i]:x==1?a.greenCcm[i]:a.blueCcm[i];
        const auto &d=x==0?b.redCcm[i]:x==1?b.greenCcm[i]:b.blueCcm[i];
        if(c.r!=d.r||c.g!=d.g||c.b!=d.b)return false;
    }
    return true;
}
int main()
{
    std::mt19937 gen(123456);
    std::uniform_int_distribution<int> byte(0,255),word(-32768,32767);
    for(bool ccm : {false,true}){
        for(int iteration=0;iteration<2048;iteration++){
            DebayerParams p{},out{};
            for(auto *table:{&p.red,&p.green,&p.blue,&p.gammaLut})for(auto &v:*table)v=byte(gen);
            for(auto *table:{&p.redCcm,&p.greenCcm,&p.blueCcm})for(auto &v:*table)
                v={static_cast<int16_t>(word(gen)),static_cast<int16_t>(word(gen)),static_cast<int16_t>(word(gen))};
            auto r=receipt(ccm);
            assert(flame::encodeIspReceipt(p,r));
            assert(flame::decodeIspReceipt(r,1,42,ccm,out));
            assert(equal(p,out,ccm));
            // decoder must not alter caller's output upon a rejected packet.
            const DebayerParams saved=out;
            auto reject=[&](auto mut,uint64_t ep=1,uint32_t frame=42,bool sameMode=true){
                auto bad=r; mut(bad);
                assert(!flame::decodeIspReceipt(bad,ep,frame,sameMode?ccm:!ccm,out));
                assert(equal(saved,out,ccm));
            };
            reject([](auto &r){r.valid=false;});
            reject([](auto &r){r.epoch=0;});
            reject([](auto &r){r.frame++;});
            reject([](auto &r){r.ccm=!r.ccm;});
            reject([](auto &r){r.black=255;});
            reject([](auto &r){r.redGain=0;});
            reject([](auto &r){r.greenGain=std::numeric_limits<float>::infinity();});
            reject([](auto &r){r.blueGain=std::numeric_limits<float>::quiet_NaN();});
            reject([](auto &r){r.blueGain=65;});
            reject([](auto &){},2);
            reject([](auto &){},1,43);
            reject([](auto &){},1,42,false);
            if(ccm){
                reject([](auto &r){r.matrix.pop_back();});
                reject([](auto &r){r.gamma.pop_back();});
                reject([](auto &r){r.rgb.push_back(0);});
            }else{
                reject([](auto &r){r.rgb.pop_back();});
                reject([](auto &r){r.matrix.push_back(0);});
                reject([](auto &r){r.gamma.push_back(0);});
            }
            assert(!flame::encodeIspReceipt(p,r)); // require fresh receipt
        }
    }
    std::cout<<"PASS actual generated IPA receipt types and exact codec: 4096 full snapshots, 61440 malformed/epoch/shape/gain rejections\n";
}
