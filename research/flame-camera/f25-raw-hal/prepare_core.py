#!/usr/bin/env python3
"""Create an independent source overlay, inputs remain untouched."""
from pathlib import Path as P
import sys,shutil,difflib
here=P(__file__).resolve().parent
src=P(sys.argv[1]).resolve()
out=P(sys.argv[2]).resolve()
out.mkdir(parents=True)
def put(p,s):
 f=out/p;f.parent.mkdir(parents=True,exist_ok=True);f.write_text(s)
def one(s,a,b):
 assert s.count(a)==1,(a[:90],s.count(a));return s.replace(a,b)
def edit(p,fun):put(p,fun((src/p).read_text()))
S='src/libcamera/software_isp/'
PIP='src/libcamera/pipeline/simple/simple.cpp'
HDR='include/libcamera/internal/software_isp/software_isp.h'
put(S+'flame_raw16_unpack.h',(here/'flame_raw16_unpack.h').read_text())
put(S+'flame_raw16_format.h','''// SPDX-License-Identifier: LGPL-2.1-or-later
#pragma once
#include <libcamera/formats.h>
#include "libcamera/internal/bayer_format.h"
namespace libcamera::flame {
inline bool isRaw16(PixelFormat f) {
 return f==formats::SBGGR16||f==formats::SGBRG16||f==formats::SGRBG16||f==formats::SRGGB16;
}
inline PixelFormat raw16For(PixelFormat packed) {
 BayerFormat b=BayerFormat::fromPixelFormat(packed);
 if (b.bitDepth!=10||b.packing!=BayerFormat::Packing::CSI2) return {};
 b.bitDepth=16;b.packing=BayerFormat::Packing::None;
 PixelFormat f=b.toPixelFormat();return isRaw16(f)?f:PixelFormat{};
}
}
''')
def dbh(s):
 s=one(s,'\tvoid process(uint32_t frame, FrameBuffer *input, FrameBuffer *output, DebayerParams params);','''\tvoid process(uint32_t frame, FrameBuffer *input, FrameBuffer *output, DebayerParams params);
#ifdef FLAME_CAMERA_ANDROID
\tvoid processWithRaw(uint32_t frame, FrameBuffer *input, FrameBuffer *output, FrameBuffer *raw, DebayerParams params);
\tunsigned int rawFrameSize() const { return rawFrameSize_; }
#endif''')
 s=one(s,'\tsize_t minInputBytes_ = 0;','''\tsize_t minInputBytes_ = 0;
#ifdef FLAME_CAMERA_ANDROID
\tunsigned int rawFrameSize_=0,rawStride_=0;
\tSize rawSize_;
#endif''')
 return s
edit(S+'debayer_cpu.h',dbh)
def dbc(s):
 s=one(s,'#include "flame_bgr_nv12.h"','#include "flame_bgr_nv12.h"\n#ifdef FLAME_CAMERA_ANDROID\n#include "flame_raw16_unpack.h"\n#include "flame_raw16_format.h"\n#include <sys/stat.h>\n#endif')
 a=s.index('if (bayerFormat.bitDepth == 10 &&\n\t    bayerFormat.packing == BayerFormat::Packing::CSI2')
 b=s.index('return 0;',a)
 s=s[:b]+'''#ifdef FLAME_CAMERA_ANDROID
\t\tif (auto raw=flame::raw16For(inputFormat);raw.isValid())
\t\t\tconfig.outputFormats.push_back(raw);
#endif
\t\t'''+s[b:]
 s=one(s,'int DebayerCpu::getOutputConfig(PixelFormat outputFormat, DebayerOutputConfig &config)\n{','''int DebayerCpu::getOutputConfig(PixelFormat outputFormat, DebayerOutputConfig &config)
{
#ifdef FLAME_CAMERA_ANDROID
\tif (flame::isRaw16(outputFormat)) {config.bpp=16;return 0;}
#endif''')
 beg=s.index('\tif (outputCfgs.size() != 1) {');end=s.index('\tSizeRange outSizeRange',beg)
 old=s[beg:end]
 s=s[:beg]+'''#ifdef FLAME_CAMERA_ANDROID
\trawFrameSize_=rawStride_=0;rawSize_={};
\tconst StreamConfiguration *processed=nullptr;
\tif (outputCfgs.empty()||outputCfgs.size()>2) return -EINVAL;
\tfor (const StreamConfiguration &cfg : outputCfgs) {
\t\tif (flame::isRaw16(cfg.pixelFormat)) {
\t\t\tif(rawFrameSize_||cfg.pixelFormat!=flame::raw16For(inputCfg.pixelFormat)||
\t\t\t   cfg.size!=inputCfg.size||cfg.size!=Size(4032,3024)) return -EINVAL;
\t\t\tstd::tie(rawStride_,rawFrameSize_)=strideAndFrameSize(cfg.pixelFormat,cfg.size);
\t\t\tif(!rawStride_||rawStride_!=cfg.stride||rawFrameSize_!=cfg.frameSize) return -EINVAL;
\t\t\trawSize_=cfg.size;
\t\t} else {
\t\t\tif(processed)return -EINVAL;
\t\t\tprocessed=&cfg;
\t\t}
\t}
\tStreamConfiguration statsConfig;
\tif(!processed) {
\t\tif(!rawFrameSize_)return -EINVAL;
\t\tstatsConfig.pixelFormat=formats::NV12;
\t\tstatsConfig.size=sizes(inputCfg.pixelFormat,inputCfg.size).max;
\t\tstd::tie(statsConfig.stride,statsConfig.frameSize)=strideAndFrameSize(statsConfig.pixelFormat,statsConfig.size);
\t\tprocessed=&statsConfig;
\t}
\tconst StreamConfiguration &outputCfg=*processed;
#else
'''+old+'''#endif
'''+s[end:]
 # raw copy once; real stats for RAW-only. Failure does not recycle until all outputs marked.
 insert=s.index('SizeRange DebayerCpu::sizes(')
 s=s[:insert]+'''#ifdef FLAME_CAMERA_ANDROID
namespace {
bool sameDma(const SharedFD &a,const SharedFD &b)
{
    struct stat x{},y{};
    if(fstat(a.get(),&x)||fstat(b.get(),&y))return true; /* unknown -> reject */
    return x.st_dev==y.st_dev&&x.st_ino==y.st_ino;
}
}
void DebayerCpu::processWithRaw(uint32_t frame,FrameBuffer *input,FrameBuffer *output,
                                FrameBuffer *raw,DebayerParams params)
{
    if(!raw) {
        if(output)process(frame,input,output,params);
        else inputBufferReady.emit(input);
        return;
    }
    const auto &captured=input->metadata();
    auto mark=[&](FrameBuffer *buf,bool valid,unsigned used) {
        auto &m=buf->_d()->metadata();
        m.status=valid?FrameMetadata::FrameSuccess:
            (captured.status==FrameMetadata::FrameCancelled?FrameMetadata::FrameCancelled:FrameMetadata::FrameError);
        m.sequence=captured.sequence;m.timestamp=captured.timestamp;
        for(auto &p:m.planes())p.bytesused=valid?used:0;
    };
    bool ok=rawFrameSize_&&rawStride_&&captured.status==FrameMetadata::FrameSuccess&&
        input->planes().size()==1&&captured.planes().size()==1&&
        raw->planes().size()==1&&raw->metadata().planes().size()==1&&
        captured.planes()[0].bytesused>=minInputBytes_&&
        captured.planes()[0].bytesused<=input->planes()[0].length&&
        raw->planes()[0].length>=rawFrameSize_&&
        !sameDma(input->planes()[0].fd,raw->planes()[0].fd);
    if(ok&&output)for(const auto&p:output->planes())if(sameDma(raw->planes()[0].fd,p.fd))ok=false;
    if(ok) {
        DmaSyncer inSync(input->planes()[0].fd,DmaSyncer::SyncType::Read);
        DmaSyncer rawSync(raw->planes()[0].fd,DmaSyncer::SyncType::Write);
        ok=inSync.isActive()&&rawSync.isActive();
        if(ok) {
            MappedFrameBuffer in(input,MappedFrameBuffer::MapFlag::Read);
            MappedFrameBuffer dst(raw,MappedFrameBuffer::MapFlag::Write);
            ok=in.isValid()&&dst.isValid()&&in.planes().size()==1&&dst.planes().size()==1&&
               in.planes()[0].size()>=captured.planes()[0].bytesused&&dst.planes()[0].size()>=rawFrameSize_&&
               flame_raw::unpack10(in.planes()[0].data(),captured.planes()[0].bytesused,inputConfig_.stride,
                   dst.planes()[0].data(),rawFrameSize_,rawStride_,rawSize_.width,rawSize_.height);
            if(ok&&!output) {
                /* RAW-only still gathers real Bayer statistics. Same crop/phase used by
                 * the preview ISP; no fake metadata or second sensor request. */
                stats_->startFrame();
                auto *base=in.planes()[0].data()+window_.x*5/4;
                for(unsigned y=window_.y;y<window_.y+window_.height;y+=2) {
                    const uint8_t *lines[3]={base+y*inputConfig_.stride,
                        base+y*inputConfig_.stride,base+(y+1)*inputConfig_.stride};
                    stats_->processLine0(y,lines);
                }
            }
        }
        bool i=inSync.finish(),r=rawSync.finish();
        ok=ok&&i&&r;
    }
    mark(raw,ok,rawFrameSize_);
    if(!ok) {
        outputBufferReady.emit(raw);
        if(output){mark(output,false,0);outputBufferReady.emit(output);}
        inputBufferReady.emit(input);
        return;
    }
    if(!output)stats_->finishFrame(frame,0);
    outputBufferReady.emit(raw);
    if(output)process(frame,input,output,params);
    else inputBufferReady.emit(input);
}
#endif

'''+s[insert:]
 return s
edit(S+'debayer_cpu.cpp',dbc)
def si(s):
 s=one(s,'#include "debayer_cpu.h"','#include "debayer_cpu.h"\n#ifdef FLAME_CAMERA_ANDROID\n#include "flame_raw16_format.h"\n#endif')
 s=one(s,'\treturn dmaHeap_.exportBuffers(count, debayer_->planeSizes(), buffers);','''#ifdef FLAME_CAMERA_ANDROID
\tif(flame::isRaw16(stream->configuration().pixelFormat)) {
\t\tunsigned bytes=debayer_->rawFrameSize();
\t\tif(!bytes||stream->configuration().frameSize!=bytes)return -EINVAL;
\t\treturn dmaHeap_.exportBuffers(count,{bytes},buffers);
\t}
#endif
\treturn dmaHeap_.exportBuffers(count, debayer_->planeSizes(), buffers);''')
 start=s.index('\t/* We only support a single stream for now. */');end=s.index('\n\treturn 0;',start)
 old=s[start:end]
 s=s[:start]+'''#ifdef FLAME_CAMERA_ANDROID
\tif(outputs.size()>2)return -EINVAL;
\tFrameBuffer *raw=nullptr,*processed=nullptr;
\tfor(const auto &[stream,buffer]:outputs){
\t\tif(!stream||!buffer)return -EINVAL;
\t\tFrameBuffer *&slot=flame::isRaw16(stream->configuration().pixelFormat)?raw:processed;
\t\tif(slot)return -EINVAL;
\t\tslot=buffer;
\t}
\tif(raw) {
\t\tif(!debayer_->rawFrameSize()||raw==processed)return -EINVAL;
\t\tqueuedInputBuffers_.push_back(input);
\t\tqueuedOutputBuffers_.push_back(raw);
\t\tif(processed)queuedOutputBuffers_.push_back(processed);
\t\tipa_->computeParams(frame);
\t\tdebayer_->invokeMethod(&DebayerCpu::processWithRaw,ConnectionTypeQueued,
\t\t\tframe,input,processed,raw,debayerParams_);
\t} else {
\t\tqueuedInputBuffers_.push_back(input);
\t\tqueuedOutputBuffers_.push_back(processed);
\t\tprocess(frame,input,processed);
\t}
#else
'''+old+'''
#endif'''+s[end:]
 return s
edit(S+'software_isp.cpp',si)
def simple(s):
 s=one(s,'#include "flame_raw10.h"','#include "flame_raw10.h"\n#include "../../software_isp/flame_raw16_format.h"')
 place='\t/* Map the pixel formats to configurations. */'
 s=one(s,place,'''#ifdef FLAME_CAMERA_ANDROID
\tif(swIsp_&&sensor_->model()=="imx363"&&sensor_->id()==flame::rearId&&
\t    std::any_of(configs_.begin(),configs_.end(),[](const auto &cfg){
\t\treturn std::any_of(cfg.outputFormats.begin(),cfg.outputFormats.end(),flame::isRaw16);
\t    }))streams_.resize(2); /* registration follows init; no pointer invalidation */
#endif

'''+place)
 s=one(s,'\t/* Find the largest stream size. */','''#ifdef FLAME_CAMERA_ANDROID
\tunsigned rawCount=0,processedCount=0;
\tfor(const auto&cfg:config_) {
\t\tif(flame::isRaw16(cfg.pixelFormat))rawCount++;else processedCount++;
\t}
\tif(rawCount>1||processedCount>1||(rawCount&&!data_->swIsp_))return Invalid;
#endif
\t/* Find the largest stream size. */''')
 # choose RAW format as highest priority if mixed, preserving CFA matching
 s=one(s,'\tfor (const StreamConfiguration &cfg : config_) {\n\t\tauto it = data_->formats_.find(cfg.pixelFormat);','''\tfor (const StreamConfiguration &cfg : config_) {
#ifdef FLAME_CAMERA_ANDROID
\t\tif(rawCount&&!flame::isRaw16(cfg.pixelFormat))continue;
#endif
\t\tauto it = data_->formats_.find(cfg.pixelFormat);''')
 # enforce exact raw combination
 s=one(s,'\t\tif (it == pipeConfig_->outputFormats.end())\n\t\t\tit = pipeConfig_->outputFormats.begin();','''\t\tif (it == pipeConfig_->outputFormats.end()) {
#ifdef FLAME_CAMERA_ANDROID
\t\t\tif(flame::isRaw16(cfg.pixelFormat))return Invalid;
#endif
\t\t\tit = pipeConfig_->outputFormats.begin();
\t\t}''')
 s=one(s,'\t\tif (!pipeConfig_->outputSizes.contains(cfg.size)) {','''#ifdef FLAME_CAMERA_ANDROID
\t\tif(flame::isRaw16(cfg.pixelFormat)) {
\t\t\tif(cfg.pixelFormat!=flame::raw16For(pipeConfig_->captureFormat))return Invalid;
\t\t\tif(cfg.size!=pipeConfig_->captureSize){cfg.size=pipeConfig_->captureSize;status=Adjusted;}
\t\t} else
#endif
\t\tif (!pipeConfig_->outputSizes.contains(cfg.size)) {''')
 # format enumeration advertise full native raw only; nonraw preserved
 s=one(s,'\t\tfor (PixelFormat format : cfg.outputFormats)\n\t\t\tformats[format].push_back(cfg.outputSizes);','''\t\tfor (PixelFormat format : cfg.outputFormats) {
#ifdef FLAME_CAMERA_ANDROID
\t\t\tif(flame::isRaw16(format))formats[format].push_back(SizeRange(cfg.captureSize));
\t\t\telse
#endif
\t\t\tformats[format].push_back(cfg.outputSizes);
\t\t}''')
 s=one(s,'\t\tcfg.pixelFormat = formats.begin()->first;\n\t\tcfg.size = formats.begin()->second[0].max;','''\t\tcfg.pixelFormat = formats.begin()->first;
\t\tcfg.size = formats.begin()->second[0].max;
#ifdef FLAME_CAMERA_ANDROID
\t\tif(role==StreamRole::Raw) {
\t\t\tauto it=std::find_if(formats.begin(),formats.end(),[](const auto&v){return flame::isRaw16(v.first);});
\t\t\tif(it==formats.end())return nullptr;
\t\t\tcfg.pixelFormat=it->first;cfg.size=it->second[0].max;
\t\t} else if(auto it=formats.find(formats::NV12);it!=formats.end()) {
\t\t\tcfg.pixelFormat=it->first;cfg.size=it->second[0].max;
\t\t}
#endif''')
 # check queueBuffers return to avoid orphan captured request; preserve nonflame generic behavior
 old='''\t\tif (converter_)
\t\t\tconverter_->queueBuffers(buffer, conversionQueue_.front().outputs);
\t\telse
\t\t\t/*
\t\t\t * request->sequence() cannot be retrieved from `buffer' inside
\t\t\t * queueBuffers because unique_ptr's make buffer->request() invalid
\t\t\t * already here.
\t\t\t */
\t\t\tswIsp_->queueBuffers(request->sequence(), buffer,
\t\t\t\t\t     conversionQueue_.front().outputs);

\t\tconversionQueue_.pop();'''
 new='''\t\tint ret=converter_
\t\t\t? converter_->queueBuffers(buffer, conversionQueue_.front().outputs)
\t\t\t: swIsp_->queueBuffers(request->sequence(),buffer,conversionQueue_.front().outputs);
\t\tif(ret){
\t\t\tauto &out=conversionQueue_.front();
\t\t\tfor(auto &[stream,buf]:out.outputs){
\t\t\t\tauto &m=buf->_d()->metadata();
\t\t\t\tm.status=FrameMetadata::FrameError;m.sequence=buffer->metadata().sequence;
\t\t\t\tm.timestamp=buffer->metadata().timestamp;
\t\t\t\tfor(auto&p:m.planes())p.bytesused=0;
\t\t\t\tpipe->completeBuffer(out.request,buf);
\t\t\t}
\t\t\tif(auto *info=frameInfo_.find(out.request->sequence()))info->metadataRequired=false;
\t\t\ttryCompleteRequest(out.request);
\t\t\tvideo_->queueBuffer(buffer);
\t\t}
\t\tconversionQueue_.pop();'''
 # exact source check
 s=one(s,old,new)
 return s
edit(PIP,simple)
patch=[]
for f in sorted(out.rglob('*')):
 if not f.is_file():continue
 p=f.relative_to(out).as_posix();o=src/p
 patch.extend(difflib.unified_diff(o.read_text().splitlines(True) if o.is_file() else [],f.read_text().splitlines(True),fromfile='a/'+p if o.is_file() else '/dev/null',tofile='b/'+p))
(here/'raw-core.patch').write_text(''.join(patch))
print(len(patch),'patch lines')
