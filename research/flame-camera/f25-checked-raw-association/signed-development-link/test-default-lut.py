from pathlib import Path
import subprocess,os,sys
if len(sys.argv)!=6: raise SystemExit('usage: test-default-lut.py BASE_SOURCE CANDIDATE_SOURCE GENERATED_BUILD ANDROID_BUILD OUT')
base,cand,gen,android,d=map(lambda x:Path(x).resolve(),sys.argv[1:]);d.mkdir(parents=True,exist_ok=True)
rel='src/ipa/simple/algorithms/lut.cpp'
def extract(p,name):
 s=(p/rel).read_text();s=s[s.index('void Lut::updateGammaTable('):s.index('void Lut::process(')]
 return s.replace('Lut::',name+'::')
head=r'''
#include <algorithm>
#include <cmath>
#include <cassert>
#include <cstring>
#include <iostream>
#include <limits>
#include <random>
#include "libcamera/internal/software_isp/debayer_params.h"
#include "libcamera/internal/matrix.h"
#include "libcamera/internal/vector.h"
#include <optional>
namespace test {
using namespace libcamera;
CTX_PLACEHOLDER
struct Old {
 void updateGammaTable(IPAContext&);
 int16_t ccmValue(unsigned, float) const;
 void prepare(IPAContext&, uint32_t, IPAFrameContext&, DebayerParams*);
};
struct New {
 void updateGammaTable(IPAContext&);
 int16_t ccmValue(unsigned, float) const;
 void prepare(IPAContext&, uint32_t, IPAFrameContext&, DebayerParams*);
};
'''
tail=r'''
static void config(IPAContext &c,bool ccm)
{
 c.ccmEnabled=ccm;c.configuration.gamma=0.5;
 c.activeState.blc.level=16;c.activeState.awb.gains={{1.f,1.f,1.f}};
 c.activeState.knobs.contrast=1.0;
 c.activeState.ccm.ccm=Matrix<float,3,3>(std::array<float,9>{1.2f,-0.1f,-0.1f, -0.2f,1.3f,-0.1f, -0.1f,-0.2f,1.3f});
 c.activeState.ccm.changed=true;
}
int run(){
 std::mt19937 gen(3648);
 std::uniform_real_distribution<float> gain(0.4f,4.f),contrast(0.f,2.f);
 std::uniform_int_distribution<int> black(1,64);
 for(bool mode:{false,true}){
   IPAContext old(16),now(16);config(old,mode);config(now,mode);
   Old a;New b;
   a.updateGammaTable(old);b.updateGammaTable(now);
   DebayerParams x{},y{};
   for(unsigned i=0;i<10000;++i){
     RGB<float> g{{gain(gen),gain(gen),gain(gen)}};
     old.activeState.awb.gains=now.activeState.awb.gains=g;
     if(i%7==0)old.activeState.blc.level=now.activeState.blc.level=black(gen);
     if(i%5==0)old.activeState.knobs.contrast=now.activeState.knobs.contrast=contrast(gen);
     old.activeState.ccm.changed=now.activeState.ccm.changed=(i%3==0);
     IPAFrameContext f{},n{};
     a.prepare(old,i,f,&x);b.prepare(now,i,n,&y);
     assert(!n.flameLut.valid);
     assert(std::memcmp(&x,&y,sizeof x)==0);
   }
 }
 // A checked CCM frame must regenerate actual gains despite unchanged
 // gamma/CCM state; legacy same conditions reproduce a stale cached LUT.
 IPAContext old(16),now(16);config(old,true);config(now,true);Old a;New b;
 a.updateGammaTable(old);b.updateGammaTable(now);
 DebayerParams x{},y{};IPAFrameContext f{},n{};
 a.prepare(old,1,f,&x);b.prepare(now,1,n,&y);
 assert(std::memcmp(&x,&y,sizeof x)==0);
 old.activeState.ccm.changed=now.activeState.ccm.changed=false;
 old.activeState.awb.gains=now.activeState.awb.gains={{2.f,1.f,1.5f}};
 now.flameCheckedParams=true;
 IPAFrameContext ff{},nn{};
 a.prepare(old,2,ff,&x);b.prepare(now,2,nn,&y);
 assert(nn.flameLut.valid&&nn.flameLut.red==2.f&&nn.flameLut.green==1.f&&nn.flameLut.blue==1.5f);
 assert(nn.flameLut.black==16&&nn.gains.red==2.f&&nn.gains.blue==1.5f);
 assert(std::memcmp(&x,&y,sizeof x)!=0);
 assert(y.redCcm[200].r==std::round(200*1.2f*2.f));
 assert(y.blueCcm[200].b==std::round(200*1.3f*1.5f));
 now.activeState.awb.gains={{std::numeric_limits<float>::quiet_NaN(),1.f,1.f}};
 IPAFrameContext bad{};
 b.prepare(now,3,bad,&y);assert(!bad.flameLut.valid);
 std::cout<<"PASS actual old/new Lut::prepare default 20,000 complete RGB/CCM table states byte-identical; checked stale-CCM refresh/gain receipt; invalid gain rejected\n";
 return 0;
}
}
int main(){return test::run();}
'''
ctx=(cand/'src/ipa/simple/ipa_context.h').read_text()
actual=ctx[ctx.index('struct IPAActiveState {'):ctx.index('struct IPAContext {')]
actual=actual.replace('struct IPAFrameContext : public FrameContext','struct IPAFrameContext')
actual+='\nstruct IPAContext { explicit IPAContext(unsigned){}; struct {float gamma=0;} configuration; IPAActiveState activeState{}; bool ccmEnabled=false, flameCheckedParams=false; };\n'
head=head.replace('CTX_PLACEHOLDER',actual)
cpp=d/'test_lut_default.cpp';cpp.write_text(head+extract(base,'Old')+extract(cand,'New')+tail)
a=android
args=['g++','-std=c++17','-O2','-Wall','-Wextra','-Werror','-fsanitize=address,undefined','-DLIBCAMERA_BASE_PRIVATE','-I'+str(cand/'include'),'-I'+str(gen/'include'),'-I'+str(a/'include'),'-I'+str(base/'include'),'-I'+str(cand/'src/ipa'),'-I'+str(base/'src/ipa'),'-I'+str(a/'include/libcamera/ipa'),str(cpp),'-o',str(d/'test_lut_default')]
subprocess.run(args,check=True)
subprocess.run([str(d/'test_lut_default')],check=True,env={**os.environ,'ASAN_OPTIONS':'detect_leaks=0'})
