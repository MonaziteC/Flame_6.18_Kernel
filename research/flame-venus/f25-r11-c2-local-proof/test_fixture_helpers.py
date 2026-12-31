#!/usr/bin/env python3
# Exercise the actual pure fixture split/plane arithmetic source outside Android.
# This never links a C2 component, allocator, wrapper, driver, or a fake gate.
import os, subprocess, tempfile
from pathlib import Path
here=Path(__file__).resolve().parent
source=(here/'c2_local_proof.cpp').read_text()
fn=source[source.index('uint64_t pts('):source.index('std::shared_ptr<C2Buffer> linear(')]
fn=fn.replace('using WorkList=std::list<std::unique_ptr<C2Work>>;\n','')
plane=source[source.index('bool planeValid('):source.index('bool graphic(')]
pre=r'''
#include "fixture_expected.h"
#include <array>
#include <vector>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <cassert>
#include <fcntl.h>
#include <signal.h>
#include <sys/stat.h>
#include <unistd.h>
#include <errno.h>
volatile sig_atomic_t stopped=0;
// Pure arithmetic field subset; not an Android view or runtime allocator.
struct C2PlaneInfo {
    uint32_t colSampling,rowSampling,allocatedDepth,bitDepth,rightShift; int32_t colInc,rowInc;
    // Equivalent arithmetic of the actual public C2PlaneInfo helper, used only
    // by this isolated host arithmetic test (no C2 runtime or fake mapping).
    ssize_t minOffset(uint32_t w,uint32_t h)const{return (w&&colInc<0?ssize_t(colInc)*(w-1):0)+(h&&rowInc<0?ssize_t(rowInc)*(h-1):0);}
    ssize_t maxOffset(uint32_t w,uint32_t h)const{return (allocatedDepth+7)/8+(w&&colInc>0?ssize_t(colInc)*(w-1):0)+(h&&rowInc>0?ssize_t(rowInc)*(h-1):0);}
};
'''
test=r'''
int main(int argc,char** argv){
    assert(argc==5);
    {Input x;assert(!fixture(argv[2],&x));}
    {Input x;assert(!fixture(argv[3],&x));}
    {Input x;assert(!fixture(argv[4],&x));}
    Input in;assert(fixture(argv[1],&in));
    assert(!in.csd.empty()&&in.frames[0].size()+in.csd.size()==fixture_aus[0].size);
    std::vector<unsigned> csdTypes;
    auto nalTypes=[](const Bytes& b){std::vector<unsigned> types;
        for(size_t i=0;i+3<=b.size();){size_t h=0;if(i+4<=b.size()&&!b[i]&&!b[i+1]&&!b[i+2]&&b[i+3]==1)h=4;else if(!b[i]&&!b[i+1]&&b[i+2]==1)h=3;
        if(h){assert(i+h<b.size());types.push_back(b[i+h]&31);i+=h+1;}else ++i;}
        return types;};
    assert((nalTypes(in.csd)==std::vector<unsigned>{7,8}));
    assert((nalTypes(in.frames[0])==std::vector<unsigned>{9,6,5}));
    for(unsigned i=1;i<FIX_N;i++){assert((nalTypes(in.frames[i])==std::vector<unsigned>{9,1}));assert(in.frames[i].size()==fixture_aus[i].size);}
    C2PlaneInfo y={1,1,8,8,0,1,384},uv={2,2,8,8,0,2,384},planar={2,2,8,8,0,1,192};
    assert(planeValid(y,1,320,192)&&planeValid(uv,2,320,192)&&planeValid(planar,2,320,192));
    auto bad=y;bad.colInc=0;assert(!planeValid(bad,1,320,192));bad=y;bad.rowInc=-1;assert(!planeValid(bad,1,320,192));
    bad=y;bad.bitDepth=10;assert(!planeValid(bad,1,320,192));bad=y;bad.allocatedDepth=16;assert(!planeValid(bad,1,320,192));
    bad=y;bad.rowInc=319;assert(!planeValid(bad,1,320,192));bad=y;bad.rowInc=0x7fffffff;assert(!planeValid(bad,1,320,192));
    assert(!planeValid(y,2,320,192));assert(!planeValid(y,1,0,192));assert(!planeValid(y,1,9000,192));
    std::vector<uint8_t> luma(384*192),chroma(384*96);
    for(unsigned n=0;n<FIX_N;n++){
        for(unsigned j=0;j<192;j++)for(unsigned i=0;i<320;i++)luma[j*384+i]=fixture_aus[n].y[(j>=96)*2+(i>=160)];
        for(unsigned j=0;j<96;j++)for(unsigned i=0;i<160;i++){chroma[j*384+2*i]=90+(n*3)%60;chroma[j*384+2*i+1]=145+(n*5)%60;}
        assert(mean(luma.data(),y,80,48)==fixture_aus[n].y[0]);assert(mean(luma.data(),y,240,48)==fixture_aus[n].y[1]);
        assert(mean(luma.data(),y,80,144)==fixture_aus[n].y[2]);assert(mean(luma.data(),y,240,144)==fixture_aus[n].y[3]);
        assert(mean(chroma.data(),uv,80,48)==90+(n*3)%60);assert(mean(chroma.data()+1,uv,80,48)==145+(n*5)%60);
        assert(pts(n)==1000000+125000*n);
    }
    assert(pts(FIX_N)==4000000);
    printf("PURE FIXTURE PASS CSD=%zu first_AU=%zu frames=%d; malformed/missing fixture & invalid plane arithmetic rejected. Not hardware.\n",in.csd.size(),in.frames[0].size(),FIX_N);
}
'''
with tempfile.TemporaryDirectory(prefix='c2local-helpers-') as tmp:
    t=Path(tmp);cpp=t/'test.cpp';cpp.write_text(pre+fn+plane+test)
    actual=(here/'fixture.h264').read_bytes();(t/'short').write_bytes(actual[:-1]);(t/'flip').write_bytes(actual[:20]+bytes([actual[20]^1])+actual[21:]);(t/'link').symlink_to(here/'fixture.h264')
    subprocess.run(['c++','-std=c++17','-O1','-g','-Wall','-Wextra','-Werror','-fsanitize=address,undefined','-fno-omit-frame-pointer','-I'+str(here),str(cpp),'-o',str(t/'test')],check=True)
    env=os.environ.copy();env.update(ASAN_OPTIONS='detect_leaks=0:halt_on_error=1',UBSAN_OPTIONS='halt_on_error=1')
    subprocess.run([str(t/'test'),str(here/'fixture.h264'),str(t/'short'),str(t/'flip'),str(t/'link')],check=True,env=env)
# Independent software reference only, to verify expected U/V constants; the
# actual target harness does not import/use FFmpeg or any software decoder.
r=subprocess.check_output(['ffmpeg','-hide_banner','-loglevel','error','-nostdin','-threads','1','-c:v','h264','-i',str(here/'fixture.h264'),'-an','-vsync','0','-pix_fmt','yuv420p','-f','rawvideo','pipe:1'])
w,h=320,192;area=w*h;assert len(r)==24*area*3//2
for i in range(24):
    frame=r[i*area*3//2:(i+1)*area*3//2]
    y,u,v=frame[:area],frame[area:area+area//4],frame[area+area//4:]
    mean=lambda plane,stride,cx,cy:(sum(plane[j*stride+k] for j in range(cy-4,cy+4) for k in range(cx-4,cx+4))+32)//64
    assert mean(u,w//2,w//4,h//4)==90+(i*3)%60
    assert mean(v,w//2,w//4,h//4)==145+(i*5)%60
print('OFFLINE REFERENCE PASS 24 exact U,V sample means; no target software fallback.')
