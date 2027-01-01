/* SPDX-License-Identifier: BSD-3-Clause */
#pragma once
#include <C2Buffer.h>
#include <C2Config.h>
#include <linux/videodev2.h>
#include <array>
#include <cstdint>
#include <functional>
#include <string>
#include <vector>

namespace android::flame_encoder {
// Only an independently verified, immutable hardware receipt may authorize
// a public candidate. Current empty lock means NO global encoder components.
struct Geometry {
 uint32_t fourcc=0,width=0,height=0,fps=0,bitrate=0;
};
struct Output {
 std::vector<uint8_t> bytes;
 int64_t pts=0;
 bool key=false,eos=false,hasFrame=false;
};
bool isQualificationGeometry(const Geometry&);
bool copyGraphicToNv12(const C2ConstGraphicBlock&,uint32_t width,uint32_t height,
                       uint32_t stride,uint32_t scan,uint8_t* dest,size_t length);
class Bridge {
public:
 Bridge()=default;
 ~Bridge();
 Bridge(const Bridge&)=delete;Bridge& operator=(const Bridge&)=delete;
 bool openExact(const std::string& node,const Geometry&);
 bool queue(const C2ConstGraphicBlock&,uint64_t index,int64_t pts);
 bool queueEos();
 // read actual currently completed EBD/FBD; no claim on empty or error.
 bool pump(const std::function<void(uint64_t)>&,
           const std::function<bool(Output&&)>&);
 bool close();
 size_t available() const;
 size_t pending() const;
 bool drained() const{return last_&&eosReturned_&&pending()==0;}
 bool opened() const{return fd_>=0;}
private:
 struct Slot {void* p=nullptr;size_t length=0;bool busy=false,eos=false;uint64_t index=0;};
 struct Pool {uint32_t type=0;std::array<Slot,32> slots{};size_t count=0;bool streaming=false;};
 int fd_=-1; Geometry g_{};Pool in_{},out_{};
 uint32_t rawBytes_=0,stride_=0,scan_=0;bool sentEos_=false,last_=false,eosReturned_=false,fault_=false;
 std::vector<uint8_t> headers_;
 int xio(unsigned long,void*);
 bool allocate(Pool&,uint32_t);
 bool enqueue(Pool&,size_t,size_t,int64_t,bool,uint64_t);
 bool releasePool(Pool&);
 bool setControl(uint32_t,int32_t);
 bool configure();
 bool pull(Pool&,v4l2_buffer&,v4l2_plane&,bool&);
 bool output(Output&,const uint8_t*,size_t,uint32_t,int64_t);
};
}
