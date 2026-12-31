#!/usr/bin/env python3
# SPDX-License-Identifier: BSD-3-Clause
from pathlib import Path
import hashlib,difflib
D=Path(__file__).resolve().parent
B=D.parent/'f25-venus-c2-mmap/upstream'
PATCH=D/'0001-c2-preflight-r11.patch'
entries={
 'v4l2/V4L2Device.cpp':'bd959a45deccf155901f5a9f3ea9675a0d0471cd8c7c5bfedde9214c916273e5',
 'v4l2/include/v4l2_codec2/v4l2/V4L2Device.h':'41702eba3176b3d4497398c75cd4b8d7465854d7630c8257ac450304d9d112ed',
 'components/include/v4l2_codec2/components/DecodeComponent.h':'51d86a5a4e20df6665088f2c2f2d1ff632a8818e5c5c0ffbe76461c75ffd342e',
 'components/include/v4l2_codec2/components/VideoDecoder.h':'6ed9dca522b70974221c97f5cc9b185814a371d2fbb301b48d3bab76fb83bff3',
 'v4l2/V4L2Decoder.cpp':'6879a95e0235bf70a6c4e37d19c7d9538cf740e36d7bae89517129ee0ca68bc3',
 'v4l2/include/v4l2_codec2/v4l2/V4L2Decoder.h':'bd5dcce58054cc01c67694ccbbff6772a0d5d845d2e5e52ee27e15c14ff24e72',
 'components/VideoFramePool.cpp':'ea3e7fed3b0fd3ab4587a034c71286e91cdfc299aa4831f256d2d588bd13a5d2',
 'components/include/v4l2_codec2/components/VideoFramePool.h':'8e15f9656c1127d9cbbf9c2d5f6ce2de53f1cbdf4b7001c56de18be2efbe9d0d',
 'components/DecodeComponent.cpp':'2f6bf36db775537fd0dd515b8b8d8163e28045f2370c2e422f06a6e6e1f37b2d',
 'v4l2/V4L2DecodeComponent.cpp':'c8cb1cc61fb3cfdfc7e9c7ced3acbd8ccf571444a753aefab1e1bb026ba89383',
}
base={}
for p,sha in entries.items():
 b=(B/p).read_bytes(); assert hashlib.sha256(b).hexdigest()==sha,p
 base[p]=b.decode()
assert hashlib.sha256((B/'common/FlameVenusVerified.cpp').read_bytes()).hexdigest()=='c27820e9e20c162c4ce8bdc0b2ef38656c5c979bc374bef78c004aac3ae35235'
work=base.copy()
def once(p,a,b):
 s=work[p];assert s.count(a)==1,(p,a);work[p]=s.replace(a,b)
p='v4l2/V4L2Decoder.cpp'
once(p,'    mVideoFramePool.reset();\n    mPendingCapture.clear();','    // Fetch worker owns only a C2 block, never the V4L2 MMAP. Invalidate\n    // callbacks and return held CAPTURE refs before stopping both queues.\n    mPendingCapture.clear();')
once(p,'''        // Try real STREAMOFF for both queues, but even failure must close the
        // file. Kernel MMAP ownership quarantine, not userspace, owns DMA safety.
        if (mOutputQueue && (mOutputQueue->isStreaming() || mOutputQueue->queuedBuffersCount()))
            ok = mOutputQueue->streamoff() && ok;
        if (mInputQueue && (mInputQueue->isStreaming() || mInputQueue->queuedBuffersCount()))
            ok = mInputQueue->streamoff() && ok;
        ok = mDevice->closeMmapDecoderSession() && ok;
    }
    mOutputQueue = nullptr;''','''        // Both STREAMOFF first. A later R11 kernel must expose actual sticky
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
    mOutputQueue = nullptr;''')
once(p,'    mSourceSeen = mLastSeen = mEosSeen = false;','    mSourceSeen = mLastSeen = mEosSeen = mDrainQueued = false;')
once(p,'''    if (mDevice->ioctl(VIDIOC_G_CTRL,&ctrl) || ctrl.value < 1 ||
        ctrl.value > static_cast<int>(kMaxBuffers-4)) return false;
    const size_t count = mOutputQueue->allocateBuffers(
        std::max(static_cast<size_t>(ctrl.value)+4,mMinNumOutputBuffers), V4L2_MEMORY_MMAP);''','''    if (mDevice->ioctl(VIDIOC_G_CTRL,&ctrl) || ctrl.value < 1 ||
        ctrl.value > static_cast<int>(kMaxBuffers)) return false;
    const size_t wanted = std::max(std::min(static_cast<size_t>(ctrl.value)+4,kMaxBuffers),
                                   mMinNumOutputBuffers);
    const size_t count = mOutputQueue->allocateBuffers(wanted, V4L2_MEMORY_MMAP);''')
once(p,'    if (mState == State::Error || mState == State::Draining || !b ||','    if (mState == State::Error || mState == State::Draining || mDrainQueued || !b ||')
once(p,'    if (mState!=State::Decoding || mDrainCb || mDecodeRequests.size()>=kMaxPendingRequests) {','    if (mState!=State::Decoding || mDrainQueued || mDrainCb || mDecodeRequests.size()>=kMaxPendingRequests) {')
once(p,'    mDecodeRequests.push({nullptr,std::move(cb)});','    mDrainQueued=true;\n    mDecodeRequests.push({nullptr,std::move(cb)});')
once(p,'        if (mDevice->ioctl(VIDIOC_DQEVENT,&e)) return errno==EAGAIN;','''        if (mDevice->ioctl(VIDIOC_DQEVENT,&e)) {
            // ACK 6.18 v4l2_event.c::__v4l2_event_dequeue returns ENOENT
            // for an empty nonblocking event list. This is not progress.
            // DQBUF and other ioctls retain their separate error semantics.
            const int error=errno;
            if (error==ENOENT || error==EAGAIN) return true;
            ALOGE("Venus VIDIOC_DQEVENT failed errno=%d",error);
            return false;
        }''')
once(p,'''    mTickPending=true;
    mTaskRunner->PostDelayedTask(FROM_HERE,::base::BindOnce(&V4L2Decoder::tick,mWeakThis),
                                 ::base::TimeDelta::FromMilliseconds(5));''','''    mTickPending=true;
    if (!mTaskRunner->PostDelayedTask(FROM_HERE,::base::BindOnce(&V4L2Decoder::tick,mWeakThis),
                                      ::base::TimeDelta::FromMilliseconds(5))) {
        mTickPending=false;
        onError();
    }''')
p='v4l2/include/v4l2_codec2/v4l2/V4L2Decoder.h'
once(p,'    bool mSourceSeen = false;','    bool mDrainQueued = false; // Set at caller drain, even before SOURCE_CHANGE.\n    bool mSourceSeen = false;')
p='components/VideoFramePool.cpp'
once(p,'''    mOutputCb = std::move(cb);
    mFetchTaskRunner->PostTask(
            FROM_HERE, ::base::BindOnce(&VideoFramePool::getVideoFrameTask, mFetchWeakThis));
    return true;''','''    mOutputCb = std::move(cb);
    if (!mFetchTaskRunner->PostTask(
            FROM_HERE, ::base::BindOnce(&VideoFramePool::getVideoFrameTask, mFetchWeakThis))) {
        mOutputCb.Reset();
        return false;
    }
    return true;''')
once(p,'''    constexpr size_t kFetchRetryDelayInit = 256;   // Initial delay: 256us
    constexpr size_t kFetchRetryDelayMax = 16384;  // Max delay: 16ms (1 frame at 60fps)
    constexpr size_t kFenceWaitTimeoutNs = 16000000;  // 16ms (1 frame at 60fps)
    static size_t sNumRetries = 0;
    static size_t sDelay = kFetchRetryDelayInit;''','''    constexpr size_t kFetchRetryDelayMax = 16384;  // Max delay: 16ms (1 frame at 60fps)
    constexpr size_t kFenceWaitTimeoutNs = 16000000;  // 16ms (1 frame at 60fps)
    // Retry state is worker-sequence-owned per pool, not process static.''')
work[p]=work[p].replace('sNumRetries','mNumFetchRetries').replace('sDelay','mFetchDelay').replace('mFetchDelay = kFetchRetryDelayInit;','mFetchDelay = 256;')
p='components/include/v4l2_codec2/components/VideoFramePool.h'
once(p,'    GetVideoFrameCB mOutputCb;','    GetVideoFrameCB mOutputCb;\n    size_t mNumFetchRetries = 0; // fetch worker sequence only\n    size_t mFetchDelay = 256;')
p='components/DecodeComponent.cpp'
once(p,'''    mDecoderTaskRunner->PostTask(
            FROM_HERE, ::base::BindOnce(&DecodeComponent::startTask, mWeakThis,
                                        ::base::Unretained(&status), ::base::Unretained(&done)));
    done.Wait();

    if (status == C2_OK) mComponentState.store(ComponentState::RUNNING);
    return status;''','''    if (!mDecoderTaskRunner->PostTask(
            FROM_HERE, ::base::BindOnce(&DecodeComponent::startTask, mWeakThis,
                                        ::base::Unretained(&status), ::base::Unretained(&done)))) {
        // No task was submitted, hence no stack event will ever be signalled.
        mDecoderThread.Stop();
        mDecoderTaskRunner = nullptr;
        return C2_CORRUPTED;
    }
    done.Wait();

    if (status == C2_OK) {
        mComponentState.store(ComponentState::RUNNING);
    } else {
        // Derived startTask must clean partially created decoder on its own
        // sequence. Do not leave a live worker in STOPPED state.
        mDecoderThread.Stop();
        mDecoderTaskRunner = nullptr;
    }
    return status;''')
once(p,'''    case VideoDecoder::DecodeStatus::kAborted:
        work->input.buffers.front().reset();
        work->worklets.front()->output.flags = static_cast<C2FrameData::flags_t>(
                work->worklets.front()->output.flags & C2FrameData::FLAG_DROP_FRAME);
        if (!(work->input.flags & C2FrameData::FLAG_END_OF_STREAM)) mOutputBitstreamIds.push(bitstreamId);

        pumpReportWork();
        return;''','''    case VideoDecoder::DecodeStatus::kAborted:
        // flushTask returns all remaining works as abandoned immediately
        // after decoder flush. Never report an aborted work as successful,
        // even if its CAPTURE callback arrived before its input cancellation.
        work->input.buffers.front().reset();
        return;''')
p='v4l2/V4L2DecodeComponent.cpp'
once(p,'''    if (!codec) {
        ALOGE("Failed to get video codec.");
        return;
    }''','''    if (!codec) {
        ALOGE("Failed to get video codec.");
        mWeakThisFactory.InvalidateWeakPtrs();
        return;
    }''')
once(p,'''    if (!mDecoder) {
        ALOGE("Failed to create V4L2Decoder for %s", VideoCodecToString(*codec));
        return;
    }''','''    if (!mDecoder) {
        ALOGE("Failed to create V4L2Decoder for %s", VideoCodecToString(*codec));
        mWeakThisFactory.InvalidateWeakPtrs();
        return;
    }''')
once(p,'''        if (mIntfImpl->queryColorAspects(&mCurrentColorAspects) != C2_OK) return;''','''        if (mIntfImpl->queryColorAspects(&mCurrentColorAspects) != C2_OK) {
            mDecoder.reset();
            mWeakThisFactory.InvalidateWeakPtrs();
            return;
        }''')
exec((D/'extend.py').read_text())
patch=''
for p,s in work.items():
 assert s!=base[p],p
 q=D/'work'/p;q.parent.mkdir(parents=True,exist_ok=True);q.write_text(s)
 patch+=''.join(difflib.unified_diff(base[p].splitlines(True),s.splitlines(True),fromfile='a/'+p,tofile='b/'+p))
PATCH.write_text(patch)
print('Patch',hashlib.sha256(PATCH.read_bytes()).hexdigest())
