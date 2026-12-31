// Copyright 2020 The Chromium Authors. All rights reserved.
// Use of this source code is governed by a BSD-style license that can be
// found in the LICENSE file.

#ifndef ANDROID_V4L2_CODEC2_V4L2_V4L2_DECODER_H
#define ANDROID_V4L2_CODEC2_V4L2_V4L2_DECODER_H

#include <stdint.h>

#include <cstdint>
#include <memory>
#include <deque>
#include <map>
#include <queue>
#include <set>
#include <chrono>
#include <optional>
#include <utility>

#include <base/callback.h>
#include <base/memory/weak_ptr.h>

#include <ui/Rect.h>
#include <ui/Size.h>
#include <v4l2_codec2/common/Fourcc.h>
#include <v4l2_codec2/common/VideoTypes.h>
#include <v4l2_codec2/components/VideoDecoder.h>
#include <v4l2_codec2/components/VideoFrame.h>
#include <v4l2_codec2/components/VideoFramePool.h>
#include <v4l2_codec2/v4l2/V4L2Device.h>

namespace android {

// Currently we only support flexible pixel 420 format YCBCR_420_888 in Android.
// Here is the list of flexible 420 format.
constexpr std::initializer_list<uint32_t> kSupportedOutputFourccs = {
        Fourcc::NV12,
};

class V4L2Decoder : public VideoDecoder {
public:
    static std::unique_ptr<VideoDecoder> Create(
            uint32_t debugStreamId, const VideoCodec& codec, const size_t inputBufferSize,
            const size_t minNumOutputBuffers, GetPoolCB getPoolCB, OutputCB outputCb,
            ErrorCB errorCb, scoped_refptr<::base::SequencedTaskRunner> taskRunner, bool isSecure);
    ~V4L2Decoder() override;

    void decode(std::unique_ptr<ConstBitstreamBuffer> buffer, DecodeCB decodeCb) override;
    void drain(DecodeCB drainCb) override;
    void flush() override;
    bool stop() override;

private:
    static constexpr size_t kNumInputBuffers = 4;
    static constexpr size_t kMaxBuffers = 32;
    enum class State { Idle, Decoding, Draining, Error };
    struct DecodeRequest {
        std::unique_ptr<ConstBitstreamBuffer> buffer;
        DecodeCB decodeCb;
    };

    V4L2Decoder(uint32_t debugStreamId, scoped_refptr<::base::SequencedTaskRunner> taskRunner);
    bool start(const VideoCodec&, size_t, size_t, GetPoolCB, OutputCB, ErrorCB, bool);
    bool openSession();
    bool closeSession();
    bool setupCapture();
    bool queueCapture(size_t id);
    bool pumpDecodeRequest();
    bool startQueuedInput();
    bool serviceEvents();
    bool serviceInput();
    bool serviceCapture();
    bool sendV4L2DecoderCmd(bool start, bool tryOnly = false);
    void tryFetchVideoFrame();
    void onVideoFrameReady(std::optional<VideoFramePool::FrameWithBlockId> frameWithBlockId);
    void finishDrain();
    void scheduleTick();
    void tick();
    void progress();
    void cancelRequests(DecodeStatus status);
    void onError();

    const uint32_t mDebugStreamId;
    uint32_t mOutputStride = 0;
    uint64_t mOutputSizeImage = 0;
    size_t mInputBufferSize = 0;
    size_t mMinNumOutputBuffers = 0;
    GetPoolCB mGetPoolCb;
    OutputCB mOutputCb;
    ErrorCB mErrorCb;
    DecodeCB mDrainCb;
    std::unique_ptr<VideoFramePool> mVideoFramePool;
    scoped_refptr<V4L2Device> mDevice;
    scoped_refptr<V4L2Queue> mInputQueue;
    scoped_refptr<V4L2Queue> mOutputQueue;
    std::queue<DecodeRequest> mDecodeRequests;
    // Separate codec-config work is never a standalone hardware buffer.
    // Its completion is linked to the first actual merged OUTPUT DQBUF.
    std::optional<DecodeRequest> mPendingCsd;
    DecodeCB mMergedCsdCb;
    int32_t mMergedCsdFrameId = -1;
    bool mFirstAuQueued = false;
    std::map<int32_t, DecodeCB> mPendingDecodeCbs;
    std::set<int32_t> mExpectedFrames;
    std::deque<V4L2ReadableBufferRef> mPendingCapture;
    ui::Size mCodedSize;
    Rect mVisibleRect;
    bool mCloseFailed = false; // sticky through error/stop; do not hide failed END
    bool mDrainQueued = false; // Set at caller drain, even before SOURCE_CHANGE.
    bool mSourceSeen = false;
    bool mLastSeen = false;
    bool mEosSeen = false;
    bool mTickPending = false;
    bool mFetchPending = false;
    State mState = State::Idle;
    std::chrono::steady_clock::time_point mLastProgress;
    scoped_refptr<::base::SequencedTaskRunner> mTaskRunner;
    ::base::WeakPtr<V4L2Decoder> mWeakThis;
    ::base::WeakPtrFactory<V4L2Decoder> mWeakThisFactory{this};
};

} // namespace android
#endif
