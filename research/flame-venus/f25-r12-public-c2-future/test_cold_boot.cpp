#include "ColdBootState.h"
#include <cassert>
#include <cstdio>
using namespace flame::public_c2;
static Snapshot baseline(){Snapshot s;s.sameBoot=s.safeBase=s.prereqReady=true;return s;}
int main(){
  {ColdBootState b(0);auto s=baseline();assert(b.step(1,s)==Action::RequestGate);
   assert(b.step(2,s)==Action::None);
   s.gateModule=s.gateReady=s.strictExclusive=s.unbound=true;
   assert(b.step(3,s)==Action::RequestCore);
   s.coreModule=s.hfiReady=true;s.unbound=false;
   assert(b.step(4,s)==Action::RequestDecoder);
   s.decoderModule=s.publicAccess=s.uniquePhysicalDecoder=true;
   assert(b.step(5,s)==Action::PublishReady);assert(b.step(6,s)==Action::None);}
  {ColdBootState b(0);auto s=baseline();s.prereqReady=false;assert(b.step(20000,s)==Action::None);assert(b.step(25000,s)==Action::PublishFailed);s.prereqReady=true;assert(b.step(25001,s)==Action::None);}
  {ColdBootState b(1);auto s=baseline();s.gateModule=true;assert(b.step(2,s)==Action::PublishFailed);}
  {ColdBootState b(1);auto s=baseline();assert(b.step(2,s)==Action::RequestGate);s.gateModule=true;s.gateFailed=true;assert(b.step(3,s)==Action::PublishFailed);}
  {ColdBootState b(1);auto s=baseline();assert(b.step(2,s)==Action::RequestGate);s.gateModule=s.gateReady=true;s.unbound=true;assert(b.step(3,s)==Action::PublishFailed);}
  {ColdBootState b(1);auto s=baseline();assert(b.step(2,s)==Action::RequestGate);s.gateModule=s.gateReady=s.strictExclusive=s.unbound=true;assert(b.step(3,s)==Action::RequestCore);s.prereqReady=false;assert(b.step(4,s)==Action::PublishFailed);}
  {ColdBootState b(1);auto s=baseline();s.sameBoot=false;assert(b.step(2,s)==Action::PublishFailed);}
  {ColdBootState b(1);auto s=baseline();s.encoderModule=true;assert(b.step(2,s)==Action::PublishFailed);}
  {ColdBootState b(1);auto s=baseline();assert(b.step(2,s)==Action::RequestGate);s.gateModule=s.gateReady=s.strictExclusive=s.unbound=true;assert(b.step(3,s)==Action::RequestCore);s.coreModule=s.hfiReady=true;s.unbound=false;assert(b.step(4,s)==Action::RequestDecoder);s.decoderModule=s.uniquePhysicalDecoder=true;assert(b.step(5,s)==Action::None);assert(b.step(25001,s)==Action::PublishFailed);s.publicAccess=true;assert(b.step(25002,s)==Action::None);}
  puts("PASS 9 cold readiness lanes: actual stage results, no retry, strict gate, timeout, physical/access proof; no hardware claim");
}
