#include <array>
#include <cassert>
#include <cstdint>
#include <iostream>
#include <map>
#include <optional>
#include <string>
#include <unordered_map>
#include <vector>
#include "libcamera/internal/flame_control_history.h"
#define LOG(...) std::cerr
namespace libcamera {
struct ControlValue {
 int v=0;
 explicit ControlValue(int value=0):v(value){}
 std::string toString() const { return std::to_string(v); }
 bool operator==(const ControlValue &o) const { return v==o.v; }
};
struct ControlId { unsigned id_; unsigned id()const{return id_;} const char* name()const{return "control";}};
using ControlIdMap=std::map<unsigned,const ControlId*>;
struct ControlInfoMap {
 ControlIdMap ids;
 const ControlIdMap &idmap()const{return ids;}
};
struct ControlList:std::map<unsigned,ControlValue>{
 ControlList()=default;
 explicit ControlList(const ControlInfoMap&){}
 bool contains(unsigned i)const{return count(i)!=0;}
 void set(unsigned i,const ControlValue &v){insert_or_assign(i,v);}
 const ControlValue&get(unsigned i)const{return at(i);}
};
struct V4L2Device {
 ControlInfoMap map;
 ControlList last;
 int error=0,clamp=0,writes=0;
 const ControlInfoMap &controls()const{return map;}
 int setControls(ControlList* c){
  if(error)return error;
  if(!c->empty())writes++;
  last=*c;
  if(clamp&&!c->empty())c->begin()->second.v++;
  return 0;
 }
};
struct DelayedControls {
 struct ControlParams{unsigned delay; bool priorityWrite;};
 struct Info:ControlValue{bool updated=false;Info()=default;Info(const ControlValue&v,bool up=true):ControlValue(v),updated(up){}};
 static constexpr unsigned listSize=16;
 struct Ring:std::array<Info,listSize>{
  Info &operator[](unsigned i){return std::array<Info,listSize>::operator[](i%listSize);}
  const Info &operator[](unsigned i)const{return std::array<Info,listSize>::operator[](i%listSize);}
 };
 V4L2Device *device_;
 std::unordered_map<const ControlId*,ControlParams>controlParams_;
 unsigned maxDelay_=2;
 uint32_t queueCount_=1,writeCount_=0;
 std::unordered_map<const ControlId*,Ring>values_;
 DelayedControls(V4L2Device*d,const ControlId*a,const ControlId*b):device_(d){
  controlParams_[a]={2,false};controlParams_[b]={2,false};
  values_[a][0]=Info(ControlValue(10),false);values_[b][0]=Info(ControlValue(20),false);
 }
 bool push(const ControlList&);
 bool pushChecked(const ControlList&);
 std::optional<ControlList>getChecked(uint32_t);
 bool applyControlsChecked(uint32_t);
};
/* ACTUAL_METHODS */
}
using namespace libcamera;
int main(){
 ControlId a{1},b{2};
 V4L2Device d;d.map.ids={{1,&a},{2,&b}};
 DelayedControls dc(&d,&a,&b);
 assert(dc.applyControlsChecked(0));
 assert(dc.getChecked(0)->get(1).v==10);
 ControlList c;c.set(1,ControlValue(30));c.set(2,ControlValue(40));
 assert(dc.pushChecked(c));
 assert(dc.applyControlsChecked(1)&&d.writes==1&&d.last.get(1).v==30&&d.last.get(2).v==40);
 assert(dc.getChecked(1)->get(1).v==10);
 assert(dc.applyControlsChecked(2));assert(dc.getChecked(2)->get(1).v==10);
 assert(dc.applyControlsChecked(3));assert(dc.getChecked(3)->get(1).v==30);
 assert(!dc.getChecked(4)&&!dc.applyControlsChecked(5)); /* gap, future */
 ControlList bad;bad.set(99,ControlValue(1));auto q=dc.queueCount_;
 assert(!dc.pushChecked(bad)&&dc.queueCount_==q);
 for(uint32_t i=4;i<50;i++)assert(dc.applyControlsChecked(i));
 assert(!dc.getChecked(0));assert(dc.getChecked(49)->get(1).v==30);
 for(int err:{-5,1}){
  V4L2Device v;v.map.ids=d.map.ids;
  DelayedControls x(&v,&a,&b);assert(x.applyControlsChecked(0));assert(x.pushChecked(c));
  v.error=err;assert(!x.applyControlsChecked(1)&&x.writeCount_==1&&x.values_[&a][1].updated);
 }
 V4L2Device v;v.map.ids=d.map.ids;DelayedControls clamped(&v,&a,&b);
 assert(clamped.applyControlsChecked(0));assert(clamped.pushChecked(c));v.clamp=1;
 assert(!clamped.applyControlsChecked(1)&&clamped.writeCount_==1&&clamped.values_[&a][1].updated);
 DelayedControls over(&d,&a,&b);unsigned n=0;
 while(over.pushChecked(c)){++n;assert(n<16);}
 assert(n==11 && over.queueCount_==12);
 DelayedControls priority(&d,&a,&b);priority.controlParams_[&a].priorityWrite=true;
 assert(!priority.applyControlsChecked(0));
 DelayedControls missing(&d,&a,&b);missing.values_.erase(&a);
 assert(!missing.applyControlsChecked(0)&&!missing.pushChecked(c)&&!missing.getChecked(0));
 assert(!flame::controlPushRoom(UINT32_MAX,UINT32_MAX,16,2));
 for(uint32_t q=1;q<60;q++)for(uint32_t w=0;w<60;w++)for(uint32_t seq=0;seq<60;seq++){
  unsigned i=seq>=2?seq-2:0;
  bool expected=seq<w&&i<q&&q-i<=16;
  auto got=flame::controlHistoryIndex(seq,q,w,16,2);
  assert(bool(got)==expected);if(got)assert(*got==i);
 }
 std::cout<<"PASS actual checked delay methods + real mock ioctl partial/clamp/gap/history/queue failures and 212400 history cases (not physical sensor proof)\n";
}
