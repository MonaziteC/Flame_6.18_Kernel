// Copyright 2020 The Chromium Authors. All rights reserved.
// Use of this source code is governed by the BSD-style license found in NOTICE.
// Flame SM8150: nonsecure H.264 stateful M2M MMAP copy-out research path.
#define LOG_TAG "FlameV4L2Decoder"
#include <v4l2_codec2/v4l2/V4L2Decoder.h>
#include <algorithm>
#include <cerrno>
#include <limits>
#include <cstdio>
#include <v4l2_codec2/common/FlameFirstAu.h>
#include <v4l2_codec2/common/FlameQualificationAu.h>
#include <base/bind.h>
#include <base/memory/ptr_util.h>
#include <base/time/time.h>
#include <log/log.h>
#include <v4l2_codec2/common/FlameMmapContract.h>
#include <v4l2_codec2/common/FlameVenusPolicy.h>
#include <v4l2_codec2/common/FlameVenusVerified.h>

namespace android {
namespace {
constexpr size_t kMaxMap = 64u * 1024u * 1024u;
constexpr size_t kMaxPendingRequests = 64;
constexpr auto kNoProgress = std::chrono::seconds(8);
bool failStage(const char* stage,int error=0) {
    // Actual per-operation diagnostics also reach the standalone host stderr.
    // No private content/payload logged; errno is captured by the caller.
    std::fprintf(stderr,"C2_DECODER_FAIL stage=%s errno=%d\n",stage,error);
    return false;
}
bool sameSize(const v4l2_pix_format_mplane& p, uint32_t fourcc) {
    return p.pixelformat == fourcc && p.num_planes == 1 &&
           p.width == flame_venus::kWidth && p.height == flame_venus::kHeight;
}
}
std::unique_ptr<VideoDecoder> V4L2Decoder::Create(
        uint32_t debugStreamId, const VideoCodec& codec, size_t inputBufferSize,
        size_t minNumOutputBuffers, GetPoolCB getPoolCb, OutputCB outputCb, ErrorCB errorCb,
        scoped_refptr<::base::SequencedTaskRunner> taskRunner, bool isSecure) {
    auto decoder = ::base::WrapUnique(new V4L2Decoder(debugStreamId, taskRunner));
    if (!decoder->start(codec, inputBufferSize, minNumOutputBuffers, std::move(getPoolCb),
                        std::move(outputCb), std::move(errorCb), isSecure)) return nullptr;
    return decoder;
}
V4L2Decoder::V4L2Decoder(uint32_t id, scoped_refptr<::base::SequencedTaskRunner> runner)
    : mDebugStreamId(id), mTaskRunner(std::move(runner)) {
    mWeakThis = mWeakThisFactory.GetWeakPtr();
}
V4L2Decoder::~V4L2Decoder() { closeSession(); }

bool V4L2Decoder::start(const VideoCodec& codec, size_t inputBufferSize,
                        size_t minNumOutputBuffers, GetPoolCB getPoolCb,
                        OutputCB outputCb, ErrorCB errorCb, bool isSecure) {
    if (!flame_venus::publicReadyGate() || codec != VideoCodec::H264 || isSecure ||
        !flame_venus::kWidth || !flame_venus::kHeight || !inputBufferSize ||
        inputBufferSize > kMaxMap || minNumOutputBuffers > kMaxBuffers) return false;
    mInputBufferSize = inputBufferSize;
    mMinNumOutputBuffers = minNumOutputBuffers;
    mGetPoolCb = std::move(getPoolCb);
    mOutputCb = std::move(outputCb);
    mErrorCb = std::move(errorCb);
    if(!openSession()){flame_venus::invalidatePublic();return false;}
    return true;
}

bool V4L2Decoder::openSession() {
    mDevice = V4L2Device::create(mDebugStreamId);
    if (!mDevice || !mDevice->open(V4L2Device::Type::kDecoder, V4L2_PIX_FMT_H264) ||
        !mDevice->hasCapabilities(V4L2_CAP_VIDEO_M2M_MPLANE | V4L2_CAP_STREAMING) ||
        !sendV4L2DecoderCmd(false, true)) return false;
    for (uint32_t type : {V4L2_EVENT_SOURCE_CHANGE, V4L2_EVENT_EOS}) {
        v4l2_event_subscription sub{};
        sub.type = type;
        if (mDevice->ioctl(VIDIOC_SUBSCRIBE_EVENT, &sub)) return false;
    }
    mInputQueue = mDevice->getQueue(V4L2_BUF_TYPE_VIDEO_OUTPUT_MPLANE);
    mOutputQueue = mDevice->getQueue(V4L2_BUF_TYPE_VIDEO_CAPTURE_MPLANE);
    if (!mInputQueue || !mOutputQueue) return false;
    const ui::Size size(flame_venus::kWidth, flame_venus::kHeight);
    auto coded = mInputQueue->setFormat(V4L2_PIX_FMT_H264, size, mInputBufferSize, 0);
    auto raw = mOutputQueue->setFormat(V4L2_PIX_FMT_NV12, size, 0);
    if (!coded || !raw || !sameSize(coded->fmt.pix_mp,V4L2_PIX_FMT_H264) ||
        !sameSize(raw->fmt.pix_mp,V4L2_PIX_FMT_NV12) ||
        !coded->fmt.pix_mp.plane_fmt[0].sizeimage ||
        coded->fmt.pix_mp.plane_fmt[0].sizeimage > kMaxMap) return false;
    const auto count = mInputQueue->allocateBuffers(kNumInputBuffers, V4L2_MEMORY_MMAP);
    if (!count || count > kMaxBuffers) return false;
    // Initially stream OUTPUT only after actual compressed AU QBUF; CAPTURE
    // starts after true SOURCE_CHANGE. No fabricated initial EOS buffer.
    mFirstAuQueued=false;
    mState = State::Idle;
    std::fprintf(stderr,"C2_DECODER_SESSION coded=%ux%u size=%u raw=%ux%u stride=%u size=%u output_slots=%zu\n",
        coded->fmt.pix_mp.width,coded->fmt.pix_mp.height,coded->fmt.pix_mp.plane_fmt[0].sizeimage,
        raw->fmt.pix_mp.width,raw->fmt.pix_mp.height,raw->fmt.pix_mp.plane_fmt[0].bytesperline,
        raw->fmt.pix_mp.plane_fmt[0].sizeimage,count);
    progress();
    return true;
}

bool V4L2Decoder::closeSession() {
    mWeakThisFactory.InvalidateWeakPtrs();
    mTickPending = mFetchPending = false;
    // Fetch worker owns only a C2 block, never the V4L2 MMAP. Invalidate
    // callbacks and return held CAPTURE refs before stopping both queues.
    mPendingCapture.clear();
    mExpectedFrames.clear();
    bool ok = true;
    if (mDevice) {
        // Both STREAMOFF first. A later R11 kernel must expose actual sticky
        // HFI teardown failures through these ioctls and final REQBUFS(0).
        // Never interpret close() alone as firmware release confirmation.
        if (mOutputQueue && (mOutputQueue->isStreaming() || mOutputQueue->queuedBuffersCount()))
            ok = mOutputQueue->streamoff() && ok;
        if (ok && mInputQueue && (mInputQueue->isStreaming() || mInputQueue->queuedBuffersCount()))
            ok = mInputQueue->streamoff();
        // Both CPU MMAP sets must be unmapped before either REQBUFS(0).
        if (ok) {
            const bool capUnmapped = !mOutputQueue || mOutputQueue->unmapMmapBuffersForRelease();
            const bool outUnmapped = !mInputQueue || mInputQueue->unmapMmapBuffersForRelease();
            ok = capUnmapped && outUnmapped;
        }
        // With both queues stopped and unmapped, last cleanup reaches END.
        // If any stop/free fails, don't retry ioctls; close/munmap only and let
        // the kernel keep uncertain DMA allocations quarantined.
        if (ok && mOutputQueue) ok = mOutputQueue->deallocateBuffers();
        if (ok && mInputQueue) ok = mInputQueue->deallocateBuffers();
        ok = mDevice->closeMmapDecoderSession() && ok;
    }
    // Close hardware before joining the independent block fetch thread.
    mVideoFramePool.reset();
    mOutputQueue = nullptr;
    mInputQueue = nullptr;
    mDevice = nullptr;
    mSourceSeen = mLastSeen = mEosSeen = mDrainQueued = mFirstAuQueued = false;
    mWeakThis = mWeakThisFactory.GetWeakPtr();
    mCloseFailed |= !ok;
    if(!ok) flame_venus::invalidatePublic();
    return ok;
}

bool V4L2Decoder::setupCapture() {
    if (mSourceSeen || !mInputQueue->isStreaming() || mState != State::Decoding) return failStage("unexpected_source_state");
    auto format = mOutputQueue->getFormat().first;
    if (!format) return failStage("capture_get_format",errno);
    const auto& p = format->fmt.pix_mp;
    if (!flame_venus::formatMatches(p.width, p.height, p.num_planes, p.pixelformat,
                                    p.plane_fmt[0].bytesperline, p.plane_fmt[0].sizeimage) ||
        p.plane_fmt[0].sizeimage > kMaxMap || p.width < flame_venus::kWidth ||
        p.height < flame_venus::kHeight || p.width > flame_venus::kWidth+128 ||
        p.height > flame_venus::kHeight+32) return failStage("capture_format_contract");
    v4l2_selection sel{};
    sel.type = V4L2_BUF_TYPE_VIDEO_CAPTURE;
    sel.target = V4L2_SEL_TGT_COMPOSE;
    if (mDevice->ioctl(VIDIOC_G_SELECTION,&sel) || sel.r.left || sel.r.top ||
        sel.r.width != flame_venus::kWidth || sel.r.height != flame_venus::kHeight) return failStage("capture_compose_selection",errno);
    v4l2_control ctrl{};
    ctrl.id = V4L2_CID_MIN_BUFFERS_FOR_CAPTURE;
    if (mDevice->ioctl(VIDIOC_G_CTRL,&ctrl) || ctrl.value < 1 ||
        ctrl.value > static_cast<int>(kMaxBuffers)) return failStage("capture_min_buffers",errno);
    const size_t wanted = std::max(std::min(static_cast<size_t>(ctrl.value)+4,kMaxBuffers),
                                   mMinNumOutputBuffers);
    const size_t count = mOutputQueue->allocateBuffers(wanted, V4L2_MEMORY_MMAP);
    if (count < static_cast<size_t>(ctrl.value) || count > kMaxBuffers) return failStage("capture_allocate_buffers",errno);
    mCodedSize = ui::Size(p.width,p.height);
    mVisibleRect = Rect(sel.r.width,sel.r.height);
    mOutputStride = p.plane_fmt[0].bytesperline;
    mOutputSizeImage = p.plane_fmt[0].sizeimage;
    // Destination uses actual visible extent, independent of kernel stride/padding.
    mVideoFramePool = mGetPoolCb.Run(ui::Size(sel.r.width,sel.r.height),
                                    HalPixelFormat::YCBCR_420_888,count);
    if (!mVideoFramePool) return failStage("capture_graphic_pool");
    for (size_t i=0;i<count;i++) if (!queueCapture(i)) return failStage("capture_initial_qbuf",errno);
    if (!mOutputQueue->streamon()) return failStage("capture_streamon",errno);
    mSourceSeen = true;
    ALOGI("Venus SOURCE_CHANGE %ux%u NV12 stride %u; MMAP slots %zu", p.width,p.height,mOutputStride,count);
    std::fprintf(stderr,"C2_DECODER_CAPTURE_READY geometry=%ux%u stride=%u size=%u slots=%zu min=%d\n",p.width,p.height,mOutputStride,p.plane_fmt[0].sizeimage,count,ctrl.value);
    progress();
    return true;
}

bool V4L2Decoder::queueCapture(size_t id) {
    auto b = mOutputQueue->getFreeBuffer(id);
    if (!b || b->getPlaneSize(0) < mOutputSizeImage || b->getPlaneSize(0) > kMaxMap ||
        !b->getPlaneMapping(0)) return false;
    b->setPlaneBytesUsed(0,0);
    b->setPlaneDataOffset(0,0);
    return std::move(*b).queueMMap();
}

// A split pair is copied once after both fences. Never re-read mutable
// config bytes after confirming their NAL boundaries.
static bool appendParameterSet(ConstBitstreamBuffer& b, unsigned type,
                               std::vector<uint8_t>& output) {
    if (b.size > flame_venus::kMaxInitialCsd - output.size() ||
        b.dmabuf.fence().wait(1000000000LL) != C2_OK) return false;
    auto mapped = b.dmabuf.map();
    if (mapped.wait(1000000000LL) != C2_OK) return false;
    C2ReadView view = mapped.get();
    if (view.error() != C2_OK || !view.data() || b.size > view.capacity()) return false;
    const size_t pos = output.size();
    output.insert(output.end(), view.data(), view.data() + b.size);
    const uint8_t* bytes = output.data() + pos;
    const size_t h = flame_venus::startCode(bytes, b.size, 0);
    return h && b.size > h + 1 && !(bytes[h] & 0x80) && (bytes[h] & 31) == type &&
           flame_venus::nextNal(bytes, b.size, h + 1) == b.size;
}

void V4L2Decoder::decode(std::unique_ptr<ConstBitstreamBuffer> b, DecodeCB cb) {
    if (mState == State::Error || mState == State::Draining || mDrainQueued || !b ||
        mDecodeRequests.size() >= kMaxPendingRequests) {
        std::move(cb).Run(DecodeStatus::kError);
        onError(); return;
    }
    if (mState == State::Idle) {
        if (!mDevice && (!flame_venus::publicReadyGate() || !openSession())) { std::move(cb).Run(DecodeStatus::kError); onError(); return; }
        mState=State::Decoding; progress();
    }
    if (!b->expectsFrame) {
        if (mFirstAuQueued || !mDecodeRequests.empty() || mPpsCallback || mMergedCsdCb || b->id<0 ||
            !b->size || b->size>flame_venus::kMaxInitialCsd ||
            b->size!=b->dmabuf.size() || b->offset!=b->dmabuf.offset()) {
            failStage("late_duplicate_or_invalid_csd");
            std::move(cb).Run(DecodeStatus::kError); onError(); return;
        }
        std::fprintf(stderr,"C2_DECODER_CSD_HELD id=%d bytes=%zu\n",b->id,b->size);
        if (mPendingCsd) {
            if (mPendingCsd->buffer->id == b->id ||
                !appendParameterSet(*mPendingCsd->buffer, 7, mSplitConfig) ||
                !appendParameterSet(*b, 8, mSplitConfig)) {
                failStage("invalid_split_sps_pps");
                std::move(cb).Run(DecodeStatus::kError);
                onError();
                return;
            }
            mPpsId = b->id;
            mPpsCallback = std::move(cb);
        } else {
            mPendingCsd.emplace(DecodeRequest{std::move(b),std::move(cb)});
        }
        progress(); // genuine input accepted but no hardware consumption yet
    } else {
        mDecodeRequests.push({std::move(b),std::move(cb)});
    }
    if (!pumpDecodeRequest()) { onError(); return; }
    scheduleTick();
}
void V4L2Decoder::drain(DecodeCB cb) {
    if (mState==State::Idle) { std::move(cb).Run(DecodeStatus::kOk); return; }
    if (mState!=State::Decoding || mDrainQueued || mDrainCb || mDecodeRequests.size()>=kMaxPendingRequests) {
        std::move(cb).Run(DecodeStatus::kError); onError(); return;
    }
    mDrainQueued=true;
    mDecodeRequests.push({nullptr,std::move(cb)});
    if (!pumpDecodeRequest()) { onError(); return; }
    scheduleTick();
}

bool V4L2Decoder::startQueuedInput() {
    if (mInputQueue->isStreaming()) return true;
    const size_t queued=mInputQueue->queuedBuffersCount();
    if (!queued) return failStage("streamon_without_real_au");
    std::fprintf(stderr,"C2_DECODER_STREAMON_OUTPUT_BEGIN queued=%zu\n",queued);
    if (!mInputQueue->streamon()) return failStage("streamon_output",errno);
    std::fprintf(stderr,"C2_DECODER_STREAMON_OUTPUT_OK queued=%zu\n",queued);
    progress();
    return true;
}

bool V4L2Decoder::pumpDecodeRequest() {
    if (mState!=State::Decoding) return true;
    while (!mDecodeRequests.empty()) {
        if (!mDecodeRequests.front().buffer) {
            // A CSD-only stream cannot be drained as though a frame existed.
            if (mPendingCsd || !mFirstAuQueued) return failStage("eos_before_first_real_au");
            // Very short streams need not supply all four initial slots.
            // Otherwise mirror the known-good native four-AU prequeue.
            if (!mInputQueue->isStreaming() && !startQueuedInput()) return false;
            if (!mSourceSeen) return true;
            if (!sendV4L2DecoderCmd(false)) return failStage("decoder_stop",errno);
            std::fprintf(stderr,"C2_DECODER_STOP_ACCEPTED\n");
            mDrainCb = std::move(mDecodeRequests.front().decodeCb);
            mDecodeRequests.pop(); mState=State::Draining; progress();
            return true;
        }
        auto b=mInputQueue->getFreeBuffer();
        if (!b) return true;
        auto& request=mDecodeRequests.front();
        const int32_t id=request.buffer->id;
        if (mPendingDecodeCbs.count(id) || mExpectedFrames.count(id) ||
            mExpectedFrames.size() >= kMaxPendingRequests || id<0 ||
            !request.buffer->expectsFrame ||
            request.buffer->size!=request.buffer->dmabuf.size() ||
            request.buffer->offset!=request.buffer->dmabuf.offset()) return failStage("input_ordinal_block");
        if (mPendingCsd && (mFirstAuQueued || mMergedCsdCb || mPendingCsd->buffer->id==id || mPpsId==id))
            return failStage("csd_frame_ordinal");
        auto inputFence = request.buffer->dmabuf.fence();
        if (inputFence.wait(1000000000LL)!=C2_OK) return failStage("input_fence");
        auto acquired = request.buffer->dmabuf.map();
        if (acquired.wait(1000000000LL)!=C2_OK) return failStage("input_map_wait");
        C2ReadView view=acquired.get();
        const size_t size=request.buffer->size, capacity=b->getPlaneSize(0);
        void* const mapping=b->getPlaneMapping(0);
        if (view.error()!=C2_OK || !view.data() || !size || size>view.capacity() ||
            !mapping || !capacity || capacity>kMaxMap) return failStage("input_map_bounds");
        size_t payload=size;
        if (mPendingCsd && mPpsCallback) {
            if (!flame_venus::mergeInitialAu(mapping, capacity, view.data(), size,
                    mSplitConfig.data(), mSplitConfig.size(), &payload))
                return failStage("split_config_merge");
            mSplitConfig.clear();
        } else if (mPendingCsd) {
            auto& config=*mPendingCsd->buffer;
            if (config.dmabuf.fence().wait(1000000000LL)!=C2_OK) return failStage("csd_fence");
            auto configMap=config.dmabuf.map();
            if(configMap.wait(1000000000LL)!=C2_OK) return failStage("csd_map_wait");
            C2ReadView cv=configMap.get();
            if(cv.error()!=C2_OK || !cv.data() || config.size>cv.capacity() ||
               !flame_venus::mergeInitialAu(mapping,capacity,view.data(),size,
                                          cv.data(),config.size,&payload)) return failStage("csd_first_au_annexb_merge");
            std::fprintf(stderr,"C2_DECODER_MERGED_FIRST_AU csd_id=%d frame_id=%d csd=%zu frame=%zu payload=%zu\n",
                         config.id,id,config.size,size,payload);
        } else if (!flame_venus::copyAccessUnit(mapping,capacity,view.data(),view.capacity(),size)) {
            return failStage("input_copy");
        }
        if(!flame_venus::qualifiedAccessUnit(static_cast<const uint8_t*>(mapping),payload,!mFirstAuQueued))
            return failStage("unqualified_avc_access_unit");
        b->setTimeStamp({.tv_sec=id,.tv_usec=0});
        b->setPlaneDataOffset(0,0); b->setPlaneBytesUsed(0,payload);
        if (!std::move(*b).queueMMap()) return failStage("qbuf_output",errno);
        if (mPendingCsd) {
            mMergedCsdFrameId=id;
            mMergedCsdCb=std::move(mPendingCsd->decodeCb);
            mPendingCsd.reset(); // C2 work callback still held until actual DQBUF
        }
        mExpectedFrames.insert(id);
        mPendingDecodeCbs.emplace(id,std::move(request.decodeCb));
        mDecodeRequests.pop();
        if (!mFirstAuQueued) mFirstQueuedAt = std::chrono::steady_clock::now();
        mFirstAuQueued=true;
        std::fprintf(stderr,"C2_DECODER_QBUF_OUTPUT id=%d bytes=%zu queued=%zu\n",id,payload,mInputQueue->queuedBuffersCount());
        const size_t initial=std::min(kNumInputBuffers,mInputQueue->allocatedBuffersCount());
        if (!mInputQueue->isStreaming() && mInputQueue->queuedBuffersCount()>=initial && !startQueuedInput()) return false;
        progress();
    }
    return true;
}

bool V4L2Decoder::serviceEvents() {
    for (size_t i=0;i<16;i++) {
        v4l2_event e{};
        if (mDevice->ioctl(VIDIOC_DQEVENT,&e)) {
            // ACK 6.18 v4l2_event.c::__v4l2_event_dequeue returns ENOENT
            // for an empty nonblocking event list. This is not progress.
            // DQBUF and other ioctls retain their separate error semantics.
            const int error=errno;
            if (error==ENOENT || error==EAGAIN) return true;
            ALOGE("Venus VIDIOC_DQEVENT failed errno=%d",error);
            return failStage("dqevent",error);
        }
        if (e.type==V4L2_EVENT_SOURCE_CHANGE) {
            std::fprintf(stderr,"C2_DECODER_DQEVENT_SOURCE changes=0x%x\n",e.u.src_change.changes);
            if (!(e.u.src_change.changes&V4L2_EVENT_SRC_CH_RESOLUTION) || !setupCapture()) return failStage("source_setup",errno);
        } else if (e.type==V4L2_EVENT_EOS) {
            if (mState!=State::Draining || mEosSeen) return failStage("unexpected_eos_event");
            std::fprintf(stderr,"C2_DECODER_DQEVENT_EOS\n");
            mEosSeen=true; progress();
        } else return failStage("unexpected_event_type");
    }
    return failStage("event_batch_limit");
}
bool V4L2Decoder::serviceInput() {
    // vb2 can return EINVAL before STREAMON. Give paced input a chance
    // to fill the four slots, then start with the available complete AUs.
    if (!mInputQueue->isStreaming()) {
        if (!mFirstAuQueued || !mInputQueue->queuedBuffersCount() ||
            std::chrono::steady_clock::now() - mFirstQueuedAt < std::chrono::milliseconds(50))
            return true;
        if (!startQueuedInput()) return false;
    }
    while (mInputQueue->queuedBuffersCount()) {
        auto [ok,b]=mInputQueue->dequeueBuffer();
        if (!ok) return failStage("dqbuf_output",errno);
        if (!b) break;
        auto ts=b->getTimeStamp();
        if (b->isError() || ts.tv_sec<0 || ts.tv_sec>INT32_MAX || ts.tv_usec) return failStage("dqbuf_output_flags_timestamp");
        const auto id=static_cast<int32_t>(ts.tv_sec);
        auto it=mPendingDecodeCbs.find(id);
        if (it==mPendingDecodeCbs.end()) return failStage("dqbuf_output_unknown_id");
        auto cb=std::move(it->second); mPendingDecodeCbs.erase(it);
        b.reset(); progress();
        std::fprintf(stderr,"C2_DECODER_DQBUF_OUTPUT id=%d\n",id);
        if (mMergedCsdCb && id==mMergedCsdFrameId) {
            auto configCb=std::move(mMergedCsdCb); mMergedCsdFrameId=-1;
            std::fprintf(stderr,"C2_DECODER_CSD_CONSUMED_WITH_FRAME id=%d\n",id);
            auto pps = std::move(mPpsCallback);
            mPpsId = -1;
            std::move(configCb).Run(DecodeStatus::kOk);
            if (pps) std::move(pps).Run(DecodeStatus::kOk);
        }
        std::move(cb).Run(DecodeStatus::kOk);
    }
    return true;
}
bool V4L2Decoder::serviceCapture() {
    while (!mLastSeen && mOutputQueue->queuedBuffersCount()) {
        auto [ok,b]=mOutputQueue->dequeueBuffer();
        if (!ok) return failStage("dqbuf_capture",errno);
        if (!b) break;
        const bool last=b->isLast();
        const auto used=b->getPlaneBytesUsed(0), offset=b->getPlaneDataOffset(0);
        if (b->planesCount()!=1 || !flame_venus::captureBounds(b->getPlaneSize(0),used,offset,
            b->isError(),last,mState==State::Draining)) return failStage("dqbuf_capture_bounds_flags");
        if (last) mLastSeen=true;
        if (used>offset) {
            auto ts=b->getTimeStamp();
            if (ts.tv_sec<0 || ts.tv_sec>INT32_MAX || ts.tv_usec ||
                mPendingCapture.size()>=mOutputQueue->allocatedBuffersCount()) return failStage("capture_id_or_queue_bounds");
            std::fprintf(stderr,"C2_DECODER_DQBUF_CAPTURE id=%ld bytes=%zu offset=%zu last=%u\n",long(ts.tv_sec),used,offset,unsigned(last));
            mPendingCapture.push_back(std::move(b));
        } else b.reset(); // empty LAST has no image and is never recycled
        progress();
    }
    return true;
}
void V4L2Decoder::tryFetchVideoFrame() {
    if (mPendingCapture.empty() || mFetchPending) return;
    if (!mVideoFramePool) { failStage("graphic_pool_missing"); onError(); return; }
    mFetchPending=mVideoFramePool->getVideoFrame(
      ::base::BindOnce(&V4L2Decoder::onVideoFrameReady,mWeakThis));
    if (!mFetchPending) { failStage("graphic_fetch_post"); onError(); }
}
void V4L2Decoder::onVideoFrameReady(std::optional<VideoFramePool::FrameWithBlockId> out) {
    mFetchPending=false;
    if (mState==State::Error) return;
    if (!out || !out->first || mPendingCapture.empty()) { failStage("graphic_fetch_result"); onError(); return; }
    auto b=std::move(mPendingCapture.front()); mPendingCapture.pop_front();
    auto frame=std::move(out->first);
    const auto id=b->bufferId();
    const auto bitstreamId=static_cast<int32_t>(b->getTimeStamp().tv_sec);
    const bool last=b->isLast();
    if (!mExpectedFrames.count(bitstreamId) || !frame->copyVenusMmap(b->getPlaneMapping(0),b->getPlaneSize(0),
        b->getPlaneBytesUsed(0),b->getPlaneDataOffset(0),
        mCodedSize.width,mCodedSize.height,mOutputStride,
        mVisibleRect.width(),mVisibleRect.height())) {
        failStage("graphic_copy_or_unexpected_bitstream_id"); b.reset(); onError(); return;
    }
    b.reset();
    if (!last && !mLastSeen && !queueCapture(id)) { failStage("capture_requeue",errno); onError(); return; }
    mExpectedFrames.erase(bitstreamId);
    frame->setBitstreamId(bitstreamId); frame->setVisibleRect(mVisibleRect);
    progress(); mOutputCb.Run(std::move(frame));
    tryFetchVideoFrame(); finishDrain(); scheduleTick();
}
void V4L2Decoder::finishDrain() {
    if (mState!=State::Draining || !mDrainCb || !flame_venus::drainComplete(
        mLastSeen,mEosSeen,mInputQueue->queuedBuffersCount(),mPendingDecodeCbs.size(),
        mPendingCapture.size(),mFetchPending)) return;
    if (!mExpectedFrames.empty() || mPendingCsd || mMergedCsdCb) { failStage("drain_incomplete_ids"); onError(); return; }
    auto cb=std::move(mDrainCb);
    // This fixed-session research path closes/reopens instead of unverified
    // decoder restart/DRC. No recovery after failed STREAMOFF.
    if (!closeSession()) { failStage("normal_drain_session_close");std::move(cb).Run(DecodeStatus::kError); onError(); return; }
    std::fprintf(stderr,"C2_DECODER_DRAIN_IOCTL_CLOSE_OK host_END_required=1\n");
    mState=State::Idle;
    std::move(cb).Run(DecodeStatus::kOk);
}
void V4L2Decoder::tick() {
    mTickPending=false;
    if (mState==State::Error || mState==State::Idle) return;
    if (!serviceEvents() || !serviceInput() || !serviceCapture() || !pumpDecodeRequest()) {
        onError(); return;
    }
    tryFetchVideoFrame(); finishDrain();
    if (mState==State::Error || mState==State::Idle) return;
    if (std::chrono::steady_clock::now()-mLastProgress>kNoProgress &&
        (mState==State::Draining || !mSourceSeen || !mPendingDecodeCbs.empty() ||
         !mDecodeRequests.empty() || !mPendingCapture.empty() || mFetchPending ||
         mExpectedFrames.size()>16)) { failStage("no_progress_timeout"); onError(); return; }
    scheduleTick();
}
void V4L2Decoder::scheduleTick() {
    if (mTickPending || mState==State::Error || mState==State::Idle) return;
    mTickPending=true;
    if (!mTaskRunner->PostDelayedTask(FROM_HERE,::base::BindOnce(&V4L2Decoder::tick,mWeakThis),
                                      ::base::TimeDelta::FromMilliseconds(5))) {
        mTickPending=false;
        onError();
    }
}
void V4L2Decoder::progress() { mLastProgress=std::chrono::steady_clock::now(); }
bool V4L2Decoder::sendV4L2DecoderCmd(bool start,bool tryOnly) {
    v4l2_decoder_cmd cmd{}; cmd.cmd=start?V4L2_DEC_CMD_START:V4L2_DEC_CMD_STOP;
    return mDevice->ioctl(tryOnly?VIDIOC_TRY_DECODER_CMD:VIDIOC_DECODER_CMD,&cmd)==0;
}
void V4L2Decoder::cancelRequests(DecodeStatus status) {
    if (mPendingCsd) {
        auto cb=std::move(mPendingCsd->decodeCb);mPendingCsd.reset();
        if (cb) std::move(cb).Run(status);
    }
    if (mMergedCsdCb) std::move(mMergedCsdCb).Run(status);
    mMergedCsdFrameId=-1;
    mSplitConfig.clear();
    mPpsId = -1;
    if (mPpsCallback) std::move(mPpsCallback).Run(status);
    while (!mDecodeRequests.empty()) {
        auto cb=std::move(mDecodeRequests.front().decodeCb); mDecodeRequests.pop();
        if (cb) std::move(cb).Run(status);
    }
    for (auto& p:mPendingDecodeCbs) if (p.second) std::move(p.second).Run(status);
    mPendingDecodeCbs.clear();
    if (mDrainCb) std::move(mDrainCb).Run(status);
}
void V4L2Decoder::flush() {
    if (mState==State::Error || mState==State::Idle) return;
    cancelRequests(DecodeStatus::kAborted);
    if (!closeSession()) onError(); else mState=State::Idle;
}
bool V4L2Decoder::stop() {
    // Intentional caller stop returns outstanding requests to the component
    // without fabricating successful work or retrying failed hardware teardown.
    const bool ok = closeSession();
    cancelRequests(DecodeStatus::kAborted);
    mState = ok && !mCloseFailed ? State::Idle : State::Error;
    return ok && !mCloseFailed;
}
void V4L2Decoder::onError() {
    // Initial public smoke candidate: a failed stream never triggers another hardware session in this service process.
    flame_venus::invalidatePublic();
    if (mState==State::Error) return;
    ALOGE("Venus MMAP decode failed; no fallback/advertised success");
    std::fprintf(stderr,"C2_DECODER_ERROR queued_cbs=%zu expected_frames=%zu pending_requests=%zu pending_capture=%zu csd_pending=%u csd_merged=%u source=%u last=%u eos=%u\n",
      mPendingDecodeCbs.size(),mExpectedFrames.size(),mDecodeRequests.size(),mPendingCapture.size(),
      unsigned(bool(mPendingCsd)),unsigned(bool(mMergedCsdCb)),unsigned(mSourceSeen),unsigned(mLastSeen),unsigned(mEosSeen));
    mState=State::Error;
    closeSession(); cancelRequests(DecodeStatus::kError);
    mErrorCb.Run();
}
} // namespace android
