/* SPDX-License-Identifier: LGPL-2.1-or-later */
#include "flame_lsc.h"
#include <cassert>
#include <chrono>
#include <iostream>
using namespace libcamera::flame_lsc;
static void pack(uint8_t *p,const std::array<uint16_t,4>&v) {
    p[4]=0;for(unsigned j=0;j<4;++j){p[j]=v[j]>>2;p[4]|=(v[j]&3u)<<(2*j);}
}
static uint16_t get(const uint8_t *p,unsigned x) {
    const auto *q=p+size_t(x/4)*5;return uint16_t(q[x%4])<<2|((q[4]>>(2*(x%4)))&3u);
}
static double oracle(const FrameParams &p,uint32_t x,uint32_t y,unsigned ch) {
    double fx=double(x)*(p.meshWidth-1)/(p.sensorWidth-1),fy=double(y)*(p.meshHeight-1)/(p.sensorHeight-1);
    unsigned i=std::min(unsigned(fx),p.meshWidth-2),j=std::min(unsigned(fy),p.meshHeight-2);
    double u=fx-i,v=fy-j;
    auto g=[&](unsigned xx,unsigned yy){return double(p.mesh[(size_t(yy)*p.meshWidth+xx)*4+ch]);};
    return (1-v)*((1-u)*g(i,j)+u*g(i+1,j))+v*((1-u)*g(i,j+1)+u*g(i+1,j+1));
}
static void run(uint32_t w,uint32_t h,uint32_t mw,uint32_t mh,Cfa cfa) {
    FrameParams p; p.enabled=true;p.requestFrame=91;p.captureSequence=37;p.sensorWidth=w;p.sensorHeight=h;
    p.cfa=cfa;p.meshWidth=mw;p.meshHeight=mh;p.black={31,49,67,83};
    p.mesh.resize(size_t(mw)*mh*4);
    for(size_t i=0;i<p.mesh.size();++i)p.mesh[i]=1.f+float((i*223+17)%933)/101.f;
    const size_t rs=size_t(w)*5/4+19,ds=size_t(w)*5/4+29;
    std::vector<uint8_t> source(rs*h,0x41),dest(ds*h,0xa5);
    for(unsigned y=0;y<h;++y)for(unsigned x=0;x<w;x+=4){
        std::array<uint16_t,4> v{};
        for(unsigned k=0;k<4;++k)v[k]=uint16_t((113*y+37*(x+k)+(x+k)*(y+3))&1023);
        pack(source.data()+y*rs+size_t(x/4)*5,v);
    }
    auto before=source;
    Plan plan;assert(plan.prepare(p));
    Applied a;assert(!plan.appliedMesh(true,a));
    const auto start=std::chrono::steady_clock::now();
    assert(plan.apply(source.data(),source.size(),rs,dest.data(),dest.size(),ds));
    const auto end=std::chrono::steady_clock::now();
    assert(before==source);
    assert(plan.appliedMesh(true,a));
    assert(a.processed&&a.requestFrame==91&&a.captureSequence==37&&a.mesh.size()==p.mesh.size());
    auto order=mosaicOrder(cfa);
    size_t differing=0;
    for(unsigned y=0;y<h;++y){
        for(unsigned x=0;x<w;++x){
            unsigned ch=order[((y&1u)<<1)|(x&1u)];
            int code=get(source.data()+y*rs,x),actual=get(dest.data()+y*ds,x);
            int expected=std::clamp(int(p.black[ch])+int(std::lround((code-int(p.black[ch]))*oracle(p,x,y,ch))),0,1023);
            assert(std::abs(actual-expected)<=1);differing+=actual!=expected;
        }
        for(size_t x=size_t(w)*5/4;x<ds;++x)assert(dest[y*ds+x]==0xa5);
    }
    if(w==4032) std::cout<<"full-frame pixels="<<size_t(w)*h<<" deviation <= 1 count="<<differing<<" host apply ms="<<std::chrono::duration_cast<std::chrono::milliseconds>(end-start).count()<<"\n";
    auto good=dest;
    assert(!plan.apply(source.data(),source.size()-1,rs,dest.data(),dest.size(),ds));
    assert(!plan.apply(source.data(),source.size(),rs,dest.data(),dest.size()-1,ds));
    assert(!plan.apply(source.data(),source.size(),rs,source.data(),source.size(),rs));
    assert(dest==good&&source==before);assert(!plan.appliedMesh(true,a));
    p.enabled=false; assert(!plan.prepare(p));
    assert(!plan.apply(source.data(),source.size(),rs,dest.data(),dest.size(),ds));
    p.enabled=true;p.mesh[0]=std::numeric_limits<float>::quiet_NaN();assert(!plan.prepare(p));
    p.mesh.assign(p.mesh.size(),1.f);assert(!plan.prepare(p));
    p.mesh[0]=33.f;assert(!plan.prepare(p));
}
int main(){
    // Compare optimized fixed-point arithmetic byte-equivalently to the
    // original two-product / 64-bit implementation over exhaustive RAW10
    // codes, limiting black values and sampled full gain range.
    for(unsigned black:{0u,1u,64u,1022u})for(unsigned raw=0;raw<=1023;++raw)
        for(unsigned gi=0;gi<=512;++gi){
            const uint32_t g=kOne+uint32_t(uint64_t(kMaxGain-kOne)*gi/512);
            const int64_t z=(int64_t(raw)-black)*g;
            const int64_t r=z<0?-((-z+kOne/2)/kOne):(z+kOne/2)/kOne;
            assert(correct(raw,black,g)==std::clamp<int64_t>(int64_t(black)+r,0,1023));
        }
    uint32_t seed=0x19871523;
    for(unsigned i=0;i<200000;++i){
        seed=1664525u*seed+1013904223u;const uint32_t a=kOne+seed%(kMaxGain-kOne+1);
        seed=1664525u*seed+1013904223u;const uint32_t b=kOne+seed%(kMaxGain-kOne+1);
        seed=1664525u*seed+1013904223u;const uint32_t w=seed%(kWeightOne+1);
        assert(lerp(a,b,w)==uint32_t((uint64_t(a)*(kWeightOne-w)+uint64_t(b)*w+kWeightOne/2)>>24));
    }
    assert(correct(64,64,2*kOne)==64);assert(correct(48,64,2*kOne)==32);
    assert(correct(1,64,2*kOne)==0);assert(correct(1010,64,2*kOne)==1023);
    assert(correct(65,64,kOne)==65);
    for(unsigned c=0;c<4;++c){run(4,2,2,2,Cfa(c));run(40,26,17,13,Cfa(c));run(124,66,64,64,Cfa(c));}
    run(4032,3024,17,13,Cfa::Rggb);
    std::cout<<"PASS RAW10 LSC synthetic all 4 CFA, actual 17x13 grid/full 4032x3024, original raw untouched, signed black/noise, exact bounds. NOT hardware calibration.\n";
}
