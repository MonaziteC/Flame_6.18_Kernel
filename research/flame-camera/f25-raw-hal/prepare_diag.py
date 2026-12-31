#!/usr/bin/env python3
"""Isolated opt-in RAW+processed physical diagnostic-only Camera3 overlay."""
from pathlib import Path as P
import sys,difflib,shutil
base=P(sys.argv[1]).resolve();dest=P(sys.argv[2]).resolve();home=P(__file__).resolve().parent
assert dest!=base and not dest.exists();shutil.copytree(base,dest)
patch=[]
def edit(p,change):
 a=(base/p).read_text();b=change(a);assert b!=a;(dest/p).write_text(b);patch.extend(difflib.unified_diff(a.splitlines(True),b.splitlines(True),fromfile='a/'+p,tofile='b/'+p))
def one(s,a,b):
 assert s.count(a)==1,(a[:90],s.count(a));return s.replace(a,b)
D='src/android/'
def dh(s):
 s=one(s,'#include <map>','''#include <map>
#if defined(FLAME_RAW_DIAGNOSTIC) && FLAME_RAW_DIAGNOSTIC
#include <chrono>
#include <libcamera/framebuffer_allocator.h>
#endif''')
 s=one(s,'\tstd::vector<CameraStream> streams_;','''\tstd::vector<CameraStream> streams_;
#if defined(FLAME_RAW_DIAGNOSTIC) && FLAME_RAW_DIAGNOSTIC
	/* Research-only: no Android stream advertised, no app buffer or image saved. */
	std::unique_ptr<libcamera::FrameBufferAllocator> rawDiagAllocator_;
	libcamera::Stream *rawDiagStream_ = nullptr;
	unsigned int rawDiagIssued_ = 0;
	std::chrono::steady_clock::time_point rawDiagDeadline_{};
#endif''')
 return s
edit(D+'camera_device.h',dh)
edit(D+'camera_request.h',lambda s:one(s,'\tlibcamera::FrameBuffer *secondInternalFrame_ = nullptr;','''\tlibcamera::FrameBuffer *secondInternalFrame_ = nullptr;
#if defined(FLAME_RAW_DIAGNOSTIC) && FLAME_RAW_DIAGNOSTIC
	libcamera::FrameBuffer *rawDiagFrame_ = nullptr; // no ownership; held by CameraDevice until flush
#endif'''))
def dc(s):
 s=one(s,'#include "camera_device.h"','''#include "camera_device.h"
#if defined(FLAME_RAW_DIAGNOSTIC) && FLAME_RAW_DIAGNOSTIC
#include <atomic>
#include <chrono>
#include <libcamera/property_ids.h>
#include <libcamera/internal/dma_buf_allocator.h>
#include <libcamera/internal/mapped_framebuffer.h>
#endif''')
 s=one(s,'\tstreams_.clear();\n\tconfig_.reset();','''\tstreams_.clear();
#if defined(FLAME_RAW_DIAGNOSTIC) && FLAME_RAW_DIAGNOSTIC
	if(rawDiagAllocator_) LOG(HAL,Info)<<"FlameRawDiag finished submitted="<<rawDiagIssued_;
	rawDiagAllocator_.reset();rawDiagStream_=nullptr;rawDiagIssued_=0;
#endif
	config_.reset();''')
 marker='\tint ret=camera_->configure(config.get());if(ret)return ret;config_=std::move(config);'
 repl='''\tint ret;
#if defined(FLAME_RAW_DIAGNOSTIC) && FLAME_RAW_DIAGNOSTIC
	/* One controlled attempt per loaded HAL process, only when the normal RAW
	 * capability remains gated off. Never create an Android RAW stream or
	 * change advertised capabilities. Any validation/allocation failure falls
	 * back to the original processed configuration before starting capture. */
	static std::atomic<bool> attempted{false};
	if(processed&&!raw&&!capabilities_.flameRawReady()&&!attempted.exchange(true)){
		try {
			auto test=camera_->generateConfiguration({StreamRole::StillCapture,StreamRole::Raw});
			if(test&&test->size()==2){
				auto &preview=test->at(0);auto &native=test->at(1);
				preview.pixelFormat=formats::NV12;preview.size=expected;preview.colorSpace=ColorSpace::Sycc;
				const PixelFormat actual=native.pixelFormat;
				native.size=Size(4032,3024);native.colorSpace=ColorSpace::Raw;
				const auto cfa=camera_->properties().get(properties::draft::ColorFilterArrangement);
				int order=actual==formats::SRGGB16?0:actual==formats::SGRBG16?1:
				          actual==formats::SGBRG16?2:actual==formats::SBGGR16?3:-1;
				if(cfa&&*cfa==order&&order>=0&&
				   test->validate()!=CameraConfiguration::Invalid&&test->size()==2&&
				   preview.pixelFormat==formats::NV12&&preview.size==expected&&
				   native.pixelFormat==actual&&native.size==Size(4032,3024)&&
				   native.stride==8064&&native.frameSize==24385536&&
				   native.bufferCount<=4&&!camera_->configure(test.get())){
					auto alloc=std::make_unique<FrameBufferAllocator>(camera_);
					Stream *st=test->at(1).stream();
					if(st&&alloc->allocate(st)>0&&alloc->buffers(st).size()<=4&&!alloc->buffers(st).empty()){
						rawDiagStream_=st;rawDiagAllocator_=std::move(alloc);
						rawDiagIssued_=0;rawDiagDeadline_=std::chrono::steady_clock::now()+std::chrono::seconds(8);
						config_=std::move(test);
						LOG(HAL,Info)<<"FlameRawDiag configured raw="<<actual.toString()<<" 4032x3024 stride=8064 max=4 deadline_s=8 CALIBRATION_UNVERIFIED";
					}
				}
			}
		} catch(...) {rawDiagAllocator_.reset();rawDiagStream_=nullptr;config_.reset();}
		if(!rawDiagAllocator_)LOG(HAL,Warning)<<"FlameRawDiag skipped: dual configure/allocate not established; preview fallback";
	}
	if(!config_){
		ret=camera_->configure(config.get());if(ret)return ret;config_=std::move(config);
	}
#else
	ret=camera_->configure(config.get());if(ret)return ret;config_=std::move(config);
#endif'''
 s=one(s,marker,repl)
 s=one(s,'\t\tif(ret){streams_.clear();config_.reset();return ret;}','''\t\tif(ret){streams_.clear();
#if defined(FLAME_RAW_DIAGNOSTIC) && FLAME_RAW_DIAGNOSTIC
			rawDiagAllocator_.reset();rawDiagStream_=nullptr;
#endif
			config_.reset();return ret;}''')
 marker='\t\tret=processControls(descriptor.get());\n\t\tif (ret) return ret;'
 s=one(s,marker,marker+'''
#if defined(FLAME_RAW_DIAGNOSTIC) && FLAME_RAW_DIAGNOSTIC
		/* Use different allocator buffers exactly once. No descriptor needs to
		 * return them to a pool, and camera_->stop drains them before freeing. */
		if(rawDiagAllocator_&&rawDiagStream_&&rawDiagIssued_<4&&
		   std::chrono::steady_clock::now()<rawDiagDeadline_){
			const auto &bufs=rawDiagAllocator_->buffers(rawDiagStream_);
			if(rawDiagIssued_<bufs.size()){
				FrameBuffer *b=bufs[rawDiagIssued_++].get();
				if(!descriptor->request_->addBuffer(rawDiagStream_,b))descriptor->rawDiagFrame_=b;
				else LOG(HAL,Warning)<<"FlameRawDiag addBuffer refused";
			}
		}
#endif''')
 marker='\tCamera3RequestDescriptor *descriptor =\n\t\treinterpret_cast<Camera3RequestDescriptor *>(request->cookie());'
 s=one(s,marker,marker+'''
#if defined(FLAME_RAW_DIAGNOSTIC) && FLAME_RAW_DIAGNOSTIC
	if(auto *r=descriptor->rawDiagFrame_){
		const auto *p=descriptor->internalFrame_;
		const auto &m=r->metadata();
		bool pair=request->status()==Request::RequestComplete&&p&&
			m.status==FrameMetadata::FrameSuccess&&p->metadata().status==FrameMetadata::FrameSuccess&&
			m.sequence==p->metadata().sequence&&m.timestamp&&m.timestamp==p->metadata().timestamp&&
			r->planes().size()==1&&m.planes().size()==1&&m.planes()[0].bytesused==24385536;
		unsigned sampled=0,above10=0,lowBits=0,zero=0;
		try {
			if(pair){
				DmaSyncer sync(r->planes()[0].fd,DmaSyncer::SyncType::Read);
				if(!sync.isActive())pair=false;
				if(pair){
					MappedFrameBuffer map(r,MappedFrameBuffer::MapFlag::Read);
					pair=map.isValid()&&map.planes().size()==1&&map.planes()[0].size()>=24385536;
					if(pair){
						const uint8_t *data=map.planes()[0].data();
						/* Non-image aggregate only; bounded full-frame sample scan, never save
						 * pixel values, spatial positions or a frame fingerprint. */
						for(size_t off=0;off<24385536;off+=2){
							unsigned v=unsigned(data[off])|(unsigned(data[off+1])<<8);
							++sampled;above10+=v>1023;lowBits+=(v&3)!=0;zero+=v==0;
						}
					}
				}
				if(!sync.finish())pair=false;
			}
		} catch(...) {pair=false;}
		const auto &md=request->metadata();
		LOG(HAL,Info)<<"FlameRawDiag paired="<<pair<<" reqSeq="<<request->sequence()
			<<" rawSeq="<<m.sequence<<" previewSeq="<<(p?p->metadata().sequence:0)
			<<" eofNs="<<m.timestamp<<" used="<<(m.planes().empty()?0:m.planes()[0].bytesused)
			<<" samples="<<sampled<<" invalid10="<<above10<<" lowBits="<<lowBits<<" zeros="<<zero
			<<" gainField="<<bool(md.get(controls::AnalogueGain))<<" expField="<<bool(md.get(controls::ExposureTime))
			<<" SOE_UNVERIFIED APPLIED_CONTROLS_UNVERIFIED NO_ANDROID_RAW";
	}
#endif''')
 return s
edit(D+'camera_device.cpp',dc)
(home/'raw-internal-diagnostic.patch').write_text(''.join(patch))
