// Copyright 2020 The Chromium Authors. All rights reserved.
// Use of this source code is governed by a BSD-style license that can be
// found in the LICENSE file.

//#define LOG_NDEBUG 0
#define LOG_TAG "VideoFramePool"

#include <v4l2_codec2/components/VideoFramePool.h>

#include <stdint.h>
#include <memory>
#include <cstdio>


#include <android/hardware/graphics/common/1.0/types.h>
#include <base/bind.h>
#include <base/memory/ptr_util.h>
#include <base/time/time.h>
#include <log/log.h>

#include <v4l2_codec2/common/VideoTypes.h>

using android::hardware::graphics::common::V1_0::BufferUsage;

namespace android {

// static
std::unique_ptr<VideoFramePool> VideoFramePool::Create(
        std::shared_ptr<C2BlockPool> blockPool, const size_t numBuffers, const ui::Size& size,
        HalPixelFormat pixelFormat, bool isSecure,
        scoped_refptr<::base::SequencedTaskRunner> taskRunner) {
    ALOG_ASSERT(blockPool != nullptr);

    uint64_t usage = static_cast<uint64_t>(BufferUsage::VIDEO_DECODER);
    if (isSecure) {
        std::fprintf(stderr,"C2_POOL_FAIL stage=secure_unsupported\n");
        return nullptr;
    }
    // CPU copy from hardware-produced MMAP capture into normal gralloc block.
    // Applies to surface-backed BUFFERQUEUE too, not just byte-buffer mode.
    usage |= C2MemoryUsage::CPU_READ | C2MemoryUsage::CPU_WRITE;
    const C2MemoryUsage memoryUsage(usage);

    std::unique_ptr<VideoFramePool> pool =
            ::base::WrapUnique(new VideoFramePool(std::move(blockPool), numBuffers, size,
                                                  pixelFormat, memoryUsage, std::move(taskRunner)));
    if (!pool->initialize()) {
        std::fprintf(stderr,"C2_POOL_FAIL stage=initialize_fetch_thread\n");
        return nullptr;
    }
    return pool;
}

VideoFramePool::VideoFramePool(std::shared_ptr<C2BlockPool> blockPool, const size_t maxBufferCount,
                               const ui::Size& size, HalPixelFormat pixelFormat,
                               C2MemoryUsage memoryUsage,
                               scoped_refptr<::base::SequencedTaskRunner> taskRunner)
      : mBlockPool(std::move(blockPool)),
        mSize(size),
        mPixelFormat(pixelFormat),
        mMemoryUsage(memoryUsage),
        mClientTaskRunner(std::move(taskRunner)) {
    ALOGV("%s(size=%dx%d)", __func__, size.width, size.height);
    ALOG_ASSERT(mClientTaskRunner->RunsTasksInCurrentSequence());
    (void)maxBufferCount; // independent C2 blocks, no V4L2 slot affinity
    DCHECK(mBlockPool);
    DCHECK(mClientTaskRunner);
}

bool VideoFramePool::initialize() {
    if (!mFetchThread.Start()) {
        ALOGE("Fetch thread failed to start.");
        return false;
    }
    mFetchTaskRunner = mFetchThread.task_runner();

    mClientWeakThis = mClientWeakThisFactory.GetWeakPtr();
    mFetchWeakThis = mFetchWeakThisFactory.GetWeakPtr();

    return true;
}

VideoFramePool::~VideoFramePool() {
    ALOGV("%s()", __func__);
    ALOG_ASSERT(mClientTaskRunner->RunsTasksInCurrentSequence());

    mClientWeakThisFactory.InvalidateWeakPtrs();

    if (mFetchThread.IsRunning()) {
        mFetchTaskRunner->PostTask(FROM_HERE,
                                   ::base::BindOnce(&VideoFramePool::destroyTask, mFetchWeakThis));
        mFetchThread.Stop();
    }
}

void VideoFramePool::destroyTask() {
    ALOGV("%s()", __func__);
    ALOG_ASSERT(mFetchTaskRunner->RunsTasksInCurrentSequence());

    mFetchWeakThisFactory.InvalidateWeakPtrs();
}

bool VideoFramePool::getVideoFrame(GetVideoFrameCB cb) {
    ALOGV("%s()", __func__);
    ALOG_ASSERT(mClientTaskRunner->RunsTasksInCurrentSequence());

    if (mOutputCb) {
        std::fprintf(stderr,"C2_POOL_FAIL stage=client_callback_already_pending\n");
        return false;
    }

    mOutputCb = std::move(cb);
    if (!mFetchTaskRunner->PostTask(
            FROM_HERE, ::base::BindOnce(&VideoFramePool::getVideoFrameTask, mFetchWeakThis))) {
        mOutputCb.Reset();
        std::fprintf(stderr,"C2_POOL_FAIL stage=fetch_post_task\n");
        return false;
    }
    return true;
}

// static
void VideoFramePool::getVideoFrameTaskThunk(
        scoped_refptr<::base::SequencedTaskRunner> taskRunner,
        std::optional<::base::WeakPtr<VideoFramePool>> weakPool) {
    ALOGV("%s()", __func__);
    ALOG_ASSERT(weakPool);

    taskRunner->PostTask(FROM_HERE,
                         ::base::BindOnce(&VideoFramePool::getVideoFrameTask, *weakPool));
}

void VideoFramePool::getVideoFrameTask() {
    ALOGV("%s()", __func__);
    ALOG_ASSERT(mFetchTaskRunner->RunsTasksInCurrentSequence());

    // Variables used to exponential backoff retry when buffer fetching times out.
    constexpr size_t kFetchRetryDelayMax = 16384;  // Max delay: 16ms (1 frame at 60fps)
    constexpr size_t kFenceWaitTimeoutNs = 16000000;  // 16ms (1 frame at 60fps)
    // Retry state is worker-sequence-owned per pool, not process static.

    C2Fence fence;
    std::shared_ptr<C2GraphicBlock> block;
    c2_status_t err = mBlockPool->fetchGraphicBlock(mSize.width, mSize.height,
                                                    static_cast<uint32_t>(mPixelFormat),
                                                    mMemoryUsage, &block, &fence);
    // C2_BLOCKING can be returned either based on the state of the block pool itself
    // or the state of the underlying buffer queue. If the cause is the underlying
    // buffer queue, then the block pool returns a null fence. Since a null fence is
    // immediately ready, we need to delay instead of trying to wait on the fence, to
    // avoid spinning.
    //
    // Unfortunately, a null fence is considered a valid fence, so the best we can do
    // to detect a null fence is to assume that any fence that is immediately ready
    // is the null fence. A false positive by racing with a real fence can result in
    // an unnecessary delay, but the only alternative is to ignore fences altogether
    // and always delay.
    if (err == C2_BLOCKING && !fence.ready()) {
        err = fence.wait(kFenceWaitTimeoutNs);
        if (err == C2_OK) {
            ALOGV("%s(): fence wait succeded, retrying now", __func__);
            mFetchTaskRunner->PostTask(
                    FROM_HERE,
                    ::base::BindOnce(&VideoFramePool::getVideoFrameTask, mFetchWeakThis));
            return;
        }
        ALOGV("%s(): fence wait unsucessful err=%d", __func__, err);
    } else if (err == C2_OMITTED) {
        // Fenced version is not supported, try legacy version.
        err = mBlockPool->fetchGraphicBlock(mSize.width, mSize.height,
                                            static_cast<uint32_t>(mPixelFormat), mMemoryUsage,
                                            &block);
    }

    if (err == C2_TIMED_OUT || err == C2_BLOCKING) {
        // First retry and powers of two only; do not turn bounded backoff
        // into high-rate console I/O. Keep retry policy unchanged.
        if ((mNumFetchRetries & (mNumFetchRetries + 1)) == 0)
            std::fprintf(stderr,"C2_POOL_WAIT stage=fetch_retry rc=%d retries=%zu delay_us=%zu size=%dx%d\n",
                         int(err),mNumFetchRetries,mFetchDelay,mSize.width,mSize.height);
        ALOGV("%s(): fetchGraphicBlock() timeout, waiting %zuus (%zu retry)", __func__, mFetchDelay,
              mNumFetchRetries + 1);
        mFetchTaskRunner->PostDelayedTask(
                FROM_HERE, ::base::BindOnce(&VideoFramePool::getVideoFrameTask, mFetchWeakThis),
                ::base::TimeDelta::FromMicroseconds(mFetchDelay));

        mFetchDelay = std::min(mFetchDelay * 4, kFetchRetryDelayMax);  // Exponential backoff
        mNumFetchRetries++;
        return;
    }

    // Reset to the default value.
    mNumFetchRetries = 0;
    mFetchDelay = 256;

    std::optional<FrameWithBlockId> frameWithBlockId;
    // Same short-circuit wait as the original; preserve real error value.
    c2_status_t fenceStatus = C2_BAD_STATE;
    if (err == C2_OK && block) fenceStatus = fence.wait(kFenceWaitTimeoutNs);
    if (err == C2_OK && block && fenceStatus == C2_OK) {
        auto frame = VideoFrame::Create(std::move(block));
        if (frame) frameWithBlockId = std::make_pair(std::move(frame),0u);
        else std::fprintf(stderr,"C2_POOL_FAIL stage=frame_create size=%dx%d\n",mSize.width,mSize.height);
    } else {
        std::fprintf(stderr,"C2_POOL_FAIL stage=graphic_block_or_fence rc=%d fence_rc=%d block=%d size=%dx%d format=%u\n",
                     int(err),int(fenceStatus),bool(block),mSize.width,mSize.height,
                     static_cast<uint32_t>(mPixelFormat));
        ALOGE("GraphicBlock allocation/fence failed: %d",err);
    }
    // No private DMA-BUF IDs, and no permanent silent callback stall on error.
    mClientTaskRunner->PostTask(
            FROM_HERE, ::base::BindOnce(&VideoFramePool::onVideoFrameReady, mClientWeakThis,
                                        std::move(frameWithBlockId)));
}

void VideoFramePool::onVideoFrameReady(std::optional<FrameWithBlockId> frameWithBlockId) {
    ALOGV("%s()", __func__);
    ALOG_ASSERT(mClientTaskRunner->RunsTasksInCurrentSequence());

    if (!frameWithBlockId) {
        std::fprintf(stderr,"C2_POOL_FAIL stage=client_no_frame\n");
        ALOGE("Failed to get GraphicBlock, abandoning all pending requests.");
        mClientWeakThisFactory.InvalidateWeakPtrs();
        mClientWeakThis = mClientWeakThisFactory.GetWeakPtr();
    }

    ALOG_ASSERT(mOutputCb);
    auto cb = std::move(mOutputCb);
    std::move(cb).Run(std::move(frameWithBlockId));
}

}  // namespace android
