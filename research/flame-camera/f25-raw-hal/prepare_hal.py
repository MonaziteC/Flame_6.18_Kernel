#!/usr/bin/env python3
from pathlib import Path as P
import sys,difflib
H=P(__file__).resolve().parent
src=P(sys.argv[1]).resolve()
provider=P(sys.argv[2]).resolve()
out=P(sys.argv[3]).resolve();out.mkdir()
def put(path,s):
 f=out/path;f.parent.mkdir(parents=True,exist_ok=True);f.write_text(s)
def one(s,a,b):
 assert s.count(a)==1,(a[:90],s.count(a));return s.replace(a,b)
def edit(path,f):put(path,f((src/path).read_text()))
D='src/android/'
def device(s):
 beg=s.index('\tstd::set<camera3_stream_t *> unique;',s.index('int CameraDevice::configureStreams'))
 end=s.index('\tfor (auto &stream : streams_) stream.camera3Stream()->priv = &stream;',beg)
 s=s[:beg]+'''\tstd::set<camera3_stream_t *> unique;
\tunsigned yuv=0,jpeg=0,raw=0;Size rawSize;
\tfor(unsigned i=0;i<stream_list->num_streams;i++){
\t\tauto *s=stream_list->streams[i];
\t\tif(!s||!unique.insert(s).second||s->stream_type!=CAMERA3_STREAM_OUTPUT||
\t\t   s->rotation!=CAMERA3_STREAM_ROTATION_0||!s->width||!s->height||
\t\t   ((s->width|s->height)&1U)||s->usage&GRALLOC_USAGE_PROTECTED||
\t\t   !capabilities_.supportsStream(s->format,Size(s->width,s->height)))return -EINVAL;
\t\tif(s->format==HAL_PIXEL_FORMAT_RAW16){
\t\t\tif(s->data_space!=HAL_DATASPACE_UNKNOWN&&s->data_space!=HAL_DATASPACE_ARBITRARY)return -EINVAL;
\t\t\traw++;rawSize=Size(s->width,s->height);
\t\t}else{
\t\t\tif(s->data_space!=HAL_DATASPACE_UNKNOWN&&s->data_space!=HAL_DATASPACE_JFIF&&s->data_space!=HAL_DATASPACE_V0_JFIF)return -EINVAL;
\t\t\tif(s->format==HAL_PIXEL_FORMAT_BLOB)jpeg++;else yuv++;
\t\t}
\t}
\tif(raw>1||jpeg>1||yuv>2)return -EINVAL;
\tbool processed=yuv||jpeg;
\tstd::vector<StreamRole> roles;
\tif(processed)roles.push_back(StreamRole::StillCapture);
\tif(raw)roles.push_back(StreamRole::Raw);
\tauto config=camera_->generateConfiguration(roles);
\tif(!config||config->size()!=roles.size())return -EINVAL;
\tconst Size expected=capabilities_.flameSourceSize();
\tconst unsigned rawIndex=processed?1:0;
\tconst PixelFormat rawFormat=raw?capabilities_.toPixelFormat(HAL_PIXEL_FORMAT_RAW16):PixelFormat{};
\tif(processed){auto &cfg=config->at(0);cfg.pixelFormat=formats::NV12;cfg.size=expected;cfg.colorSpace=ColorSpace::Sycc;}
\tif(raw){auto &cfg=config->at(rawIndex);if(!rawFormat.isValid()||rawSize!=Size(4032,3024))return -EINVAL;
\t\tcfg.pixelFormat=rawFormat;cfg.size=rawSize;cfg.colorSpace=ColorSpace::Raw;}
\tif(config->validate()==CameraConfiguration::Invalid||config->size()!=roles.size())return -EINVAL;
\tif(processed){const auto&cfg=config->at(0);if(cfg.pixelFormat!=formats::NV12||cfg.size!=expected||cfg.stride<expected.width)return -EINVAL;}
\tif(raw){const auto&cfg=config->at(rawIndex);if(cfg.pixelFormat!=rawFormat||cfg.size!=rawSize||cfg.stride!=rawSize.width*2||cfg.frameSize!=cfg.stride*rawSize.height)return -EINVAL;}
\tint ret=camera_->configure(config.get());if(ret)return ret;config_=std::move(config);
\tstreams_.reserve(stream_list->num_streams);
\tCameraStream *owners[2]={};
\tfor(unsigned i=0;i<stream_list->num_streams;i++){
\t\tauto*s=stream_list->streams[i];
\t\tunsigned idx=s->format==HAL_PIXEL_FORMAT_RAW16?rawIndex:0;
\t\ts->usage|=GRALLOC_USAGE_HW_CAMERA_WRITE|GRALLOC_USAGE_SW_WRITE_OFTEN;
\t\tstreams_.emplace_back(this,config_.get(),owners[idx]?CameraStream::Type::Mapped:CameraStream::Type::Internal,s,owners[idx],idx);
\t\tret=streams_.back().configure();
\t\tif(ret){streams_.clear();config_.reset();return ret;}
\t\tif(!owners[idx])owners[idx]=&streams_.back();
\t}
'''+s[end:]
 old='''\t\tdescriptor->internalOwner_=&streams_.front();
\t\tdescriptor->internalFrame_=streams_.front().getBuffer();
\t\tif (!descriptor->internalFrame_) return -ENOMEM;
\t\tret=descriptor->request_->addBuffer(streams_.front().stream(),descriptor->internalFrame_);
\t\tif (ret) return ret;'''
 new='''\t\tstd::set<CameraStream *> owners;
\t\tfor(auto &b:descriptor->buffers_){
\t\t\tauto *owner=b.stream->type()==CameraStream::Type::Mapped?b.stream->sourceStream():b.stream;
\t\t\tif(!owner||owner->type()!=CameraStream::Type::Internal)return -EINVAL;
\t\t\towners.insert(owner);
\t\t}
\t\tfor(auto *owner:owners){
\t\t\tFrameBuffer *buffer=owner->getBuffer();
\t\t\tif(!buffer)return -ENOMEM;
\t\t\tif(!descriptor->internalFrame_){descriptor->internalOwner_=owner;descriptor->internalFrame_=buffer;}
\t\t\telse if(!descriptor->secondInternalFrame_){descriptor->secondInternalOwner_=owner;descriptor->secondInternalFrame_=buffer;}
\t\t\telse{owner->putBuffer(buffer);return -EINVAL;}
\t\t\tret=descriptor->request_->addBuffer(owner->stream(),buffer);if(ret)return ret;
\t\t}'''
 s=one(s,old,new)
 s=one(s,'\t    descriptor->internalFrame_->metadata().status != FrameMetadata::FrameSuccess','''\t    descriptor->internalFrame_->metadata().status != FrameMetadata::FrameSuccess||
\t    (descriptor->secondInternalFrame_&&
\t     (descriptor->secondInternalFrame_->metadata().status!=FrameMetadata::FrameSuccess||
\t      descriptor->secondInternalFrame_->metadata().timestamp!=descriptor->internalFrame_->metadata().timestamp||
\t      descriptor->secondInternalFrame_->metadata().sequence!=descriptor->internalFrame_->metadata().sequence))''')
 return s
edit(D+'camera_device.cpp',device)
edit(D+'camera_request.h',lambda s:one(s,'\tlibcamera::FrameBuffer *internalFrame_ = nullptr;','\tlibcamera::FrameBuffer *internalFrame_ = nullptr;\n\tCameraStream *secondInternalOwner_ = nullptr;\n\tlibcamera::FrameBuffer *secondInternalFrame_ = nullptr;'))
edit(D+'camera_request.cpp',lambda s:one(s,'\t\tinternalOwner_->putBuffer(internalFrame_);','\t\tinternalOwner_->putBuffer(internalFrame_);\n\tif(secondInternalOwner_&&secondInternalFrame_)secondInternalOwner_->putBuffer(secondInternalFrame_);'))
def pp(s):
 s=one(s,'#include <libcamera/formats.h>','#include <libcamera/formats.h>\n#include "../libcamera/software_isp/flame_raw16_format.h"\n#include "../libcamera/software_isp/flame_raw16_unpack.h"')
 s=one(s,'int FlamePostProcessor::configure(const StreamConfiguration &in, const StreamConfiguration &out)\n{','''int FlamePostProcessor::configure(const StreamConfiguration &in, const StreamConfiguration &out)
{
\tif(flame::isRaw16(in.pixelFormat)){
\t\tif(in.pixelFormat!=out.pixelFormat||in.size!=out.size||in.size!=Size(4032,3024)||
\t\t   in.stride!=in.size.width*2||in.frameSize!=in.stride*in.size.height)return -EINVAL;
\t\tinput_=in;output_=out;return 0;
\t}''')
 s=one(s,'\tauto *source = buffer->srcBuffer;\n\tif (!source', '''\tauto *source = buffer->srcBuffer;
\tif(flame::isRaw16(input_.pixelFormat)){
\t\tif(!source||source->metadata().status!=FrameMetadata::FrameSuccess||
\t\t   source->planes().size()!=1||source->metadata().planes().size()!=1||
\t\t   source->metadata().planes()[0].bytesused!=input_.frameSize)return -EIO;
\t\tint ret=awaitFence(buffer->fence);if(ret)return ret;
\t\tbuffer->dstBuffer=std::make_unique<CameraBuffer>(buffer->camera3Buffer,output_.pixelFormat,output_.size,PROT_WRITE,0);
\t\tif(!buffer->dstBuffer->isValid()||buffer->dstBuffer->numPlanes()!=1)return -EINVAL;
\t\tDmaSyncer sync(source->planes()[0].fd,DmaSyncer::SyncType::Read);
\t\tif(!sync.isActive())return -EIO;
\t\tMappedFrameBuffer mapping(source,MappedFrameBuffer::MapFlag::Read);
\t\tbool ok=false;
\t\tif(mapping.isValid()&&mapping.planes().size()==1&&mapping.planes()[0].size()>=input_.frameSize){
\t\t\tauto out=buffer->dstBuffer->plane(0);
\t\t\tok=flame_raw::copy16(mapping.planes()[0].data(),input_.frameSize,input_.stride,
\t\t\t    out.data(),out.size(),buffer->dstBuffer->stride(0),input_.size.width,input_.size.height);
\t\t}
\t\tbool ended=sync.finish();
\t\treturn ok&&ended?0:-EIO;
\t}
\tif (!source''')
 return s
edit(D+'flame_post_processor.cpp',pp)
edit(D+'mm/flame_mapper5_bridge.h',lambda s:one(s,'FLAME_MAPPER_BLOB = 2','FLAME_MAPPER_BLOB = 2, FLAME_MAPPER_RAW16 = 3'))
def camBuffer(s):
 s=one(s,'#include <libcamera/formats.h>','#include <libcamera/formats.h>\n#include "../../libcamera/software_isp/flame_raw16_format.h"')
 return one(s,'\t\telse if (format == formats::MJPEG)\n\t\t\tkind = FLAME_MAPPER_BLOB;','\t\telse if (format == formats::MJPEG)\n\t\t\tkind = FLAME_MAPPER_BLOB;\n\t\telse if(flame::isRaw16(format))kind=FLAME_MAPPER_RAW16;')
edit(D+'mm/flame_camera_buffer.cpp',camBuffer)
# Provider's stable ABI remains same signatures, adds an explicit kind. Pinned Android minigbm
# maps HAL RAW16 to DRM_FORMAT_R16. Reject unknown plane layout rather than guessing.
def providerEdit(s):
 s=one(s,"                   r8=fourcc('R','8',' ',' ');","                   r8=fourcc('R','8',' ',' '),r16=fourcc('R','1','6',' ');")
 s=one(s,'(kind!=FLAME_MAPPER_NV&&kind!=FLAME_MAPPER_BLOB))','(kind!=FLAME_MAPPER_NV&&kind!=FLAME_MAPPER_BLOB&&kind!=FLAME_MAPPER_RAW16))')
 s=one(s,'    } else {\n        uint64_t logical=0;','''    } else if(kind==FLAME_MAPPER_RAW16) {
        using C=gc::PlaneLayoutComponentType;
        uint64_t logical=0;
        if(a.requested!=PixelFormat::RAW16||a.format!=r16||a.count!=1||
           a.w!=width||a.h!=height||width%4||height%2||
           a.plane[0].horizontalSubsampling!=1||a.plane[0].verticalSubsampling!=1||
           a.plane[0].components.size()!=1||
           a.plane[0].components[0].type.name!=componentName||
           a.plane[0].components[0].type.value!=static_cast<int64_t>(C::R)||
           a.plane[0].components[0].offsetInBits!=0||a.plane[0].components[0].sizeInBits!=16||
           !within(a.plane[0],uint64_t(width)*2,height,width,16,a.allocation,logical))
            return fail(t,-ENOTSUP);
        o.length[0]=logical;o.stride[0]=a.plane[0].strideInBytes;
    } else {
        uint64_t logical=0;''')
 return s
put('provider/flame_mapper5_stablec.cpp',providerEdit((provider/'flame_mapper5_stablec.cpp').read_text()))
put('provider/flame_mapper5_bridge.h',one((provider/'flame_mapper5_bridge.h').read_text(),'FLAME_MAPPER_BLOB = 2','FLAME_MAPPER_BLOB = 2, FLAME_MAPPER_RAW16 = 3'))
patch=[]
for f in sorted(out.rglob('*')):
 if not f.is_file():continue
 p=f.relative_to(out).as_posix()
 if p.startswith('provider/'):o=provider/f.name
 else:o=src/p
 patch.extend(difflib.unified_diff(o.read_text().splitlines(True),f.read_text().splitlines(True),fromfile='a/'+p,tofile='b/'+p))
(H/'raw-hal-provider.patch').write_text(''.join(patch))
print(len(patch),'patch lines; provider component contract to be verified against real minigbm')
